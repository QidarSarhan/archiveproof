# Changelog

## 0.4.1

- In text mode, a file whose suffix ArchiveProof does not read, such as `.7z`, now gets the advice that the format is not supported, with the list of suffixes that are. JSON, NDJSON and quiet output, report fields and exit codes are unchanged.
- Repeat the release scan and the mutation run on 0.4.0, and document that the fixed limit of 100,000 distinct paths is reached before the default member limit.
- Add a test that the scanner imports no module for network access or for starting programs.

## 0.4.0

- `archiveproof scan FILE` now works without `--root`. The archive's own folder becomes the scan root. Existing commands with `--root` behave as before.
- In text mode, a wrong command or an unreadable file now prints one line of advice after `INVALID_USAGE` or `INVALID_INPUT`. JSON, NDJSON and quiet output, report fields and exit codes are unchanged.
- Add `--show-names`. Text output then prints the name of each entry with a finding, in escaped ASCII and shortened to 200 characters. It is off by default and is not available with JSON, NDJSON or quiet output.
- Add `--version`.

## 0.3.1

- Scan archives with many repeated folder names faster. An 80 MiB TAR of paths about 2,000 folders deep took 4 seconds instead of 16 on the same Linux machine. Results, limits and messages are unchanged. Old and new versions gave the same output on 20,000 generated and damaged archives.
- Rewrite the skill's command instructions so that an agent stays in your project folder and calls the script by its full path. In a test with seven AI models, 59 of 59 commands pointed at the right script and archive, compared with 53 of 59 before.
- Measure peak memory, test live Windows junctions, and add example workflows for Python and npm releases.

## 0.3.0

- Install the CLI with pip from the GitHub tag or a trusted checkout. The wheel includes both demo archives and exposes the existing scanner as `archiveproof` and `python -I -m archiveproof`. The package is not on PyPI.
- Add a composite GitHub Action that scans filenames and globs, writes a job summary and fails on blocked or incomplete scans, errors or a pattern that matches nothing. CI runs it on Linux, Windows and macOS.
- Document [known limitations](skills/archiveproof/references/limits.md#known-limitations). Scanner behavior is unchanged from 0.2.1.

## 0.2.1

- Security: TAR files with an old GNU header could hide a path prefix that ArchiveProof ignored. Python's `tarfile` joins that prefix to the member name, so an archive that passed could write outside the target folder when extracted without a filter. ArchiveProof now rejects any data in that header area with an input error, including the access times that GNU tar writes for incremental backups. Versions 0.1.0 and 0.2.0 are affected.
- Security: ZIP entries marked as made on a non-Unix system could carry a symbolic link or setuid bits that ArchiveProof ignored. The npm package `extract-zip` 2.0.1 still creates such links. They now report R003 or R004. Versions 0.1.0 and 0.2.0 are affected.
- Correct the Arabic README. ArchiveProof checks archive structure only and does not judge what the files do.
- Replace vague notes in the documentation with recorded output and precise limits.

## 0.2.0

- Local PAX headers now accept and ignore validated `mtime`, `atime`, `ctime`, `uname`, `gname`, `uid`, `gid` and `comment`. Path and link overrides still apply. Size overrides, sparse metadata and unknown keys still fail.
- R004 now allows execute bits by default. It still blocks setuid, setgid and world-writable entries. Use `--deny-exec` to restore the previous regular-file check. `--allow-rule R004` still suppresses every R004 finding.
- R005 raises the default ratio limit from 10 to 100 and checks ratios only above 1 MiB of expansion per ZIP member, running ZIP total or gzip TAR stream. `--max-ratio` can lower the limit but cannot remove the threshold. Absolute size limits are unchanged.
- TAR files whose long names were cut right after a slash in the 100-byte header field are accepted when the PAX path confirms the cut. Other files with a trailing slash still fail.

## 0.1.0 (initial release)

- Scaffold product metadata and freeze the scan contract, rule catalog, parser budgets, and report schema.
