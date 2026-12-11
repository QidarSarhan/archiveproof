# ArchiveProof independent code review

## Medium

1. **On POSIX, a selected path can resolve to a different archive.** `skills/archiveproof/scripts/archiveproof.py:82–108, 168–182, 866–874`, `tests/test_input.py:21–33`. A POSIX directory can contain both a file literally named `nested\sample.zip` and a file named `sample.zip` inside `nested/`. Passing the former name splits it at the backslash and opens the latter. If the selected archive would be blocked and the nested archive is clean, the command returns a passing report for the wrong file. The report omits the path, so the caller cannot detect the substitution from the result.

2. **The local-only input contract is unenforced on POSIX mounts.** `skills/archiveproof/scripts/archiveproof.py:82–108, 145–182`, `SECURITY.md:3, 5`, `product.json:32–35`. A regular file with one link under a user-controlled NFS mount can meet every implemented POSIX check. Mount paths have ordinary local-looking syntax, and the POSIX opener never checks the filesystem type. Scanning that file can read archive data over the network despite the stated local-only, network-free contract. Behavior on a live mount is UNVERIFIED.

3. **The build loads non-fixture sources into memory without a size bound.** `tools/build.py:54–62, 65–77, 89–93, 123–137`. Replace the bundled `SKILL.md` in a trusted checkout with an accidentally oversized regular file. Even `--check` calls `read_bytes()` on it before running the contract tests. `--dist` also assembles the entire stored ZIP in memory. Both paths retain the source bytes, and the command's error handler excludes `MemoryError`. Peak memory and the failure mode on a particular host are UNVERIFIED.

## Low

4. **The build crashes on a syntax error in its fact-test module.** `tools/build.py:80–86, 123–137`, `tests/test_facts.py:14–18`. Introduce a syntax error in `tests/test_facts.py` while leaving the demo fixtures intact. Both build modes reach `runpy.run_path`, which compiles the test module before unittest can run. The builder catches only `OSError` and `ValueError`, so the syntax error escapes as a traceback.

5. **The path-syntax test can pass after validation of repeated separators is removed.** `tests/test_security.py:19–44`, `skills/archiveproof/scripts/archiveproof.py:71–79, 91–94, 108, 145–169`. The fixture creates `sample.zip` at the root and never creates `sub/`. If the opener accepts empty interior components, `sub//sample.zip` reaches filesystem inspection as `sub/sample.zip`. The missing directory still produces `InvalidInput` before `os.open`. Both assertions pass even though the malformed path would now be accepted if the nested file existed.

6. **The scanner-scope drift test accepts contradictory security prose.** `tests/test_facts.py:37–43`, `tools/build.py:80–86`, `SECURITY.md:9`. Keep the opener sentence and the UNPROVEN marker in an HTML comment and replace the visible paragraph with a claim that the CLI bypasses the opener. The test searches raw text for two substrings, so the scope check still passes and `--check` can accept the changed documentation.

## Five-line summary

- Six source-confirmed defects rank three medium and three low.
- POSIX input resolution can select a different archive and leaves filesystem locality unchecked.
- The build has unbounded source reads and an uncaught failure when its fact-test module cannot compile.
- Two contract tests can pass despite the regressions they claim to guard against.
- UNVERIFIED: live junction handling, mounted-filesystem behavior, downstream extraction, agent-host prompt injection, and runtime outcomes.
