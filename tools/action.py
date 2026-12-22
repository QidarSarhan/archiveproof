"""Local composite action. Keep file selection and reporting out of the shell."""

import fnmatch
import json
import os
from pathlib import Path
import runpy
import stat
import sys


SCANNER = Path(__file__).resolve().parents[1] / "skills/archiveproof/scripts/archiveproof.py"


def patterns(files):
    for line in files.replace("\r\n", "\n").split("\n"):
        if not line:
            continue
        parts = line.replace("\\", "/").split("/")
        if ":" in line or ".." in parts or "" in parts or "\r" in line:
            raise ValueError("invalid relative path")
        yield tuple(part for part in parts if part != ".")


def select(root, files, scanner):
    # Validate before listing, including Windows drive and reparse-point checks.
    directory = scanner["_input_path"](root, "probe.zip").parent
    if os.name == "nt":
        scanner["_check_windows_attributes"](Path(directory.anchor))
    pending = [(directory, parts) for parts in patterns(files) if parts]
    seen = set()
    matches = set()
    while pending:
        folder, parts = pending.pop()
        if (folder, parts) in seen:
            continue
        seen.add((folder, parts))
        if os.name == "nt":
            scanner["_check_windows_attributes"](folder)
        scanner["_reject_link"](folder.lstat())
        head, *tail = parts
        recursive = head == "**"
        if recursive and tail:
            pending.append((folder, tuple(tail)))
        for path in folder.iterdir():
            if path.name != head and not fnmatch.fnmatchcase(path.name, head):
                continue
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                if recursive or tail:
                    scanner["_reject_link"](info)
                    pending.append((path, parts if recursive else tuple(tail)))
                else:
                    # Report a folder with an archive's name instead of skipping it.
                    matches.add(path.relative_to(directory).as_posix())
            elif not tail:
                matches.add(path.relative_to(directory).as_posix())
            elif not recursive:
                scanner["_reject_link"](info)
    return sorted(matches)


def quoted(text):
    # Keep even hostile names on one line, out of runner commands and Markdown.
    label = json.dumps(text, ensure_ascii=True)
    for char in "#:<>&":
        label = label.replace(char, f"\\u{ord(char):04x}")
    return label


def describe(name, report):
    label = quoted(name)
    rules = sorted({f["rule_id"] for f in report["findings"] if not f["suppressed"]})
    detail = report["error"] or ", ".join(rules)
    complete = str(report["complete"]).lower()
    line = f'{report["status"]} complete={complete} exit={report["exit_code"]} {label}'
    return f"{line} {detail}" if detail else line


def main():
    failed = True
    lines = []
    if sys.version_info < (3, 11):
        lines.append("Python 3.11 or later is required.")
    else:
        scanner = runpy.run_path(str(SCANNER))
        root = os.environ.get("AP_ROOT", ".")
        deny = os.environ.get("AP_DENY_EXEC", "false").lower()
        try:
            if deny not in ("true", "false"):
                raise ValueError("invalid deny-exec")
            wanted = os.environ.get("AP_FILES", "").replace("\r\n", "\n").split("\n")
            found = {line: select(root, line, scanner) for line in wanted if line}
        except (OSError, ValueError):
            lines.append("Invalid or inaccessible root, files pattern or deny-exec value.")
        else:
            # A pattern without a match may be a forgotten or misspelled archive.
            missing = [line for line, names in found.items() if not names]
            lines.extend(f"No files matched {quoted(line)}." for line in missing)
            if not found:
                lines.append("No files matched. The files input is empty.")
            failed = not found or bool(missing)
            for name in sorted({name for names in found.values() for name in names}):
                rules = scanner["RuleEvaluator"](deny_exec=deny == "true")
                report = scanner["_scan_report"](root, name, rules)
                lines.append(describe(name, report))
                if report["status"] != "pass" or not report["complete"] or report["exit_code"]:
                    failed = True

    for line in lines:
        print(line)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as output:
            output.write("\n## ArchiveProof\n\n")
            output.writelines(f"    {line}\n" for line in lines)
    if outputs := os.environ.get("GITHUB_OUTPUT"):
        with open(outputs, "a", encoding="utf-8") as output:
            output.write(f"results={json.dumps(lines)}\n")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
