# ArchiveProof build log

## Run 1

- Added .github/workflows/ci.yml as a disabled scaffold, .gitattributes, .gitignore, CHANGELOG.md, LICENSE, README.md, SECURITY.md, and product.json.
- Added docs/ci.md, docs/schema.json and the demo capture placeholder. Added SKILL.md, agents/openai.yaml, references/input-format.md, references/limits.md, references/rules.md, and scripts/archiveproof.py under skills/archiveproof. Reserved assets/demo for Run 7.
- Added tests/test_facts.py with three static contract tests covering metadata, rule catalog parity, schema version, and finding budget. Reserved test_input.py, test_zip.py, test_tar.py, test_rules.py, test_cli.py, test_security.py, and test_build.py under tests. Added the tools/build.py entry point scaffold.
- Froze single-disk ZIP without ZIP64, plain and gzip TAR, bounded TAR extension support, fixed parser budgets, selected suffixes, and bounded report error codes. Runtime entry point fails closed pending later runs. Demo fixtures and capture belong to Run 7. CI wiring and packaging belong to Run 8.
- The requested study file and prior build log were absent. Read the dossier draft referenced by P10 state for this bounded draft. Dossier review and owner release gates are **UNPROVEN**.
- **UNPROVEN** covers Python execution and tests, validation with a JSON Schema validator, scanner and resolver behavior, resource suitability, platform and host compatibility, and demo behavior. Reviewed source without running Git or Python.

## Run 2

- Implemented the local input opener in skills/archiveproof/scripts/archiveproof.py. It validates relative path components, checks the root and path ancestors, rejects links and nonregular inputs, and checks the read-only descriptor's identity and link metadata before returning it with its stat result. Input failures use the fixed INVALID_INPUT diagnostic.
- Added tests in tests/test_input.py and tests/test_security.py for regular binary input, missing paths, directory boundaries, traversal and Windows path syntax, symlinks, hard links, FIFOs, reparse metadata, descriptor identity, and cleanup on descriptor failure. Updated SECURITY.md to reflect the resolver and its trust boundary.
- The requested study file was absent. Read the dossier draft referenced by P10 state. CLI integration is scheduled for Run 6.
- Reread the source and tests without executing Git or Python. Python execution, test outcomes, Windows/POSIX behavior including live junction checks, and dossier and owner release gates are **UNPROVEN**.

## Run 3

- Updated skills/archiveproof/scripts/archiveproof.py with virtual member normalization, ambiguous name rejection, decoded and canonical name budgets, collision tracking, and R001–R007 evaluation over normalized records. The evaluator retains sorted findings, applies the R004 waiver, and signals policy limit stops to future readers.
- Added isolated synthetic tests in tests/test_rules.py for path boundaries, Unicode and case-fold aliases, file and directory conflicts, links, permissions and suppression, size and count thresholds, ZIP and gzip TAR ratios, compression findings, and finding budget exhaustion.
- Virtual root directory records are accepted. Other member types resolving to the virtual root and member components with leading spaces are treated as invalid input.
- The requested study file was absent. The dossier path referenced by P10 state did not resolve.
- Re-read the runtime and tests without running Git or Python. Test outcomes, reader and CLI integration, platform behavior, collision-tracker resource use, and dossier and owner release gates are **UNPROVEN**.

## Run 4

- Implemented bounded ZIP and wheel metadata scanning in skills/archiveproof/scripts/archiveproof.py. The reader validates single-disk trailers, directory records, local headers, descriptors, member extents, and parser budgets. It passes decoded virtual paths, type, mode, and declared sizes to the existing evaluator. Recognized excluded compression records R007 and makes the scan incomplete.
- Added 20 synthetic test methods in tests/test_zip.py for stored and deflated ZIP, wheel suffix handling, name and mode rules, malformed and unsupported structures, header consistency, parser budgets, and policy stops.
- Documented the accepted ZIP layout, descriptor forms, name encodings, extra fields, and ZIP64 count boundary in skills/archiveproof/references/limits.md. ZIP CRC and payload integrity are outside the scan contract.
- The requested 01_STUDY/STUDY.md was absent. Read the dossier draft at ../../Reviews/_scratch/archiveproof-dossier-draft.md.
- Re-read the implementation and tests without running Git or Python. Test results, CLI integration, platform and archive compatibility, parser resource usage, independent dossier review, and owner release gates are **UNPROVEN**.


## Run 5

- Added bounded plain TAR and single-member gzip scanning in skills/archiveproof/scripts/archiveproof.py. The reader verifies structural headers, padding and end records, checks gzip integrity when it reaches the trailer, applies bounded local PAX and GNU name extensions, and sends normalized entries to the rule evaluator.
- Added 18 synthetic test methods in tests/test_tar.py covering format and suffix matching, entry types, extensions, stream integrity, parser budgets, policy limits, early stops and retained findings. Updated skills/archiveproof/references/limits.md with the accepted TAR and gzip variants.
- The requested 01_STUDY/STUDY.md was absent. Read the dossier draft at ../../Reviews/_scratch/archiveproof-dossier-draft.md.
- Re-read the source and tests without running Git or Python. Test results, archive and platform compatibility, parser resource usage, CLI integration, independent dossier review, and owner release gates are **UNPROVEN**.

## Run 6

- Updated skills/archiveproof/scripts/archiveproof.py to route scan through the local descriptor opener and bounded ZIP, wheel, and TAR readers. Added text, JSON, NDJSON, and quiet reporting, fixed stderr diagnostics, and explain from the existing rule catalog. Reports retain observed findings, mark early stops incomplete, and apply error priority before the lowest unsuppressed rule exit.
- Added 16 test methods in tests/test_cli.py covering routing, help, explain, report formats, deterministic ordering, R004 suppression, completeness, exit priority, and fixed diagnostics. Updated skills/archiveproof/references/input-format.md with the CLI behavior for usage errors, report format labels, and decimal syntax.
- The requested 01_STUDY/STUDY.md was absent. Read the P10 dossier draft at ../../Reviews/_scratch/archiveproof-dossier-draft.md.
- Re-read the implementation and tests without running Git or Python. CLI execution, test outcomes, schema validation, and Windows/POSIX behavior are **UNPROVEN**. Demo remains scheduled for Run 7.


## Run 7

- Added skills/archiveproof/assets/demo/sample-flagged.zip and sample-baseline.zip. Each stores one synthetic sample.txt member with a fixed 1980-01-01 timestamp and identical payload. The UNIX regular-file mode is 0666 for flagged and 0644 for baseline. Windows tar.exe listed both modes and streamed both matching payloads to stdout. A byte comparison found only the expected mode-byte difference.
- Updated skills/archiveproof/scripts/archiveproof.py to scan the bundled fixtures through the existing local input and report path with default policy. Demo defaults to flagged and supports text, JSON, NDJSON and quiet output.
- Updated README.md, skills/archiveproof/SKILL.md, skills/archiveproof/references/input-format.md and limits.md, docs/ci.md, and docs/demo/archiveproof-output.txt. Added GitHub Actions and GitLab CI examples and labeled the transcript as expected output.
- Added four methods to tests/test_cli.py for the flagged default, baseline JSON and NDJSON, quiet output and invalid options, and exact fixture metadata and contents.
- The requested 01_STUDY/STUDY.md was absent. Read ../../Reviews/_scratch/archiveproof-dossier-draft.md instead. Re-read the changed source and tests without running Git or Python. CLI execution, observed demo output and timing, test results, CI integration, platform parity, host behavior and owner release gates are **UNPROVEN**.

## Run 8

- Implemented tools/build.py --check to regenerate and compare both synthetic fixture ZIPs in memory and run the existing metadata, rule and schema contract checks. Implemented --dist to check drift and write dist/archiveproof-skill.zip and dist/SHA256SUMS. The bundle uses a fixed skill file list, sorted stored entries, fixed timestamps and Unix modes. The builder assumes a trusted checkout without concurrent untrusted writers.
- Updated .github/workflows/ci.yml for Python 3.11 unittest discovery and drift checks on Linux and Windows. The workflow follows the sibling CI conventions and uses standard-library tests.
- Added eight tests in tests/test_build.py covering fixture and facts drift, check-only behavior, exact ZIP contents and exclusion of unrelated files, byte stability, checksum, both installed demo stages, and rejection of a linked skill source.
- The requested 01_STUDY/STUDY.md was absent. Read ../../Reviews/_scratch/archiveproof-dossier-draft.md instead.
- Re-read the implementation and tests without running Git or Python. Test results, generated bundle and checksum, fixture byte parity with Python, installed demo and host behavior, and CI results are **UNPROVEN**.

## Run 9

- Windows fixture smoke used PowerShell 5.1.26100.9818 and Windows tar.exe (bsdtar 3.8.9). For both bundled ZIPs, listing with tar.exe -tvf and streaming sample.txt to stdout with tar.exe -xOf returned exit 0. Each listed one 37-byte sample.txt with mode 0666 for flagged and 0644 for baseline. Both printed the same fictional line, "The paper moon is made of cardboard." The checks wrote no extracted files.
- Windows and POSIX ArchiveProof CLI smoke, actual demo output and timing, unittest and drift checks, CI results, distribution ZIP and checksum, and installed-bundle smoke remain **UNPROVEN**. Reviewed the existing demo and installed-bundle tests and the Windows/Ubuntu CI configuration. The demo transcript remains expected output.
- Reviewed the Codex-facing skill instructions and agents/openai.yaml. Live installation, discovery, explicit invocation, argument handling, prompt-injection handling, and host data handling remain **UNPROVEN**. Extractor parity, parser resource use, and default limit suitability also remain **UNPROVEN**.
- Checked P10-archiveproof/00_STATE.md and the product metadata. The official USPTO/EUIPO/WIPO trademark check and Qidar's distribution approval are **UNPROVEN**. The repository is still QidarSarhan/archiveproof, pending Qidar's update. Apache-2.0 remains provisional pending owner confirmation. The requested 01_STUDY/STUDY.md was absent, so the referenced dossier draft was reviewed. Independent dossier review remains **UNPROVEN**. No distribution was attempted.
- The only file changed was BUILD_LOG.md. This run added no tests and ran neither Git nor Python.


## Fix run (review 2)

- 1 (High). Bounded retained canonical path prefixes at 100,000 nodes per scan. Added a TAR boundary test that checks shared prefixes and preserved findings.
- 2 (Medium). Reject source files with a link count other than one. Added a hard-linked skill source test.
- 3 (Medium). Restore the previous bundle or remove a first-build bundle when checksum replacement fails. Added fault-injection tests for both paths. Two-file publication is not atomic. Concurrent output access, interruption, and rollback failure are outside the recovery contract. Live Windows lock behavior is **UNPROVEN**.
- 4 (Medium). Compare each fixture with a read limited to the generated length plus one byte before loading other sources. Added a test that fails on an unbounded read.
- 5 (Low). Recognize a matching signed descriptor when its first three words also match the unsigned form. Added signed and unsigned tests using virtual payload offsets.
- 6 (Low). Pass parsed fractions directly to the evaluator. Added CLI coverage for a small decimal with a 4,301-digit denominator.
- 7 (Low). Compare active agent metadata with the expected layout and values. Added build-check cases with drift masked by comments in each reviewed setting.
- 8 (Low). Make the network-root test fail if root syntax reaches filesystem inspection.
- 9 (Low). Located the canonical report schema under the skill, updated its links, and included it in the release ZIP. Added a bundled link resolution test.
- 10 (Low). Updated security scope and product metadata to describe the connected scanner. Added a documentation contract check.

Re-read source and regressions without running Python or Git. Test execution, CI, locked-file recovery, live junction handling, Windows/POSIX parity, parser resource use, agent-host prompt-injection handling, installed behavior, and downstream extraction behavior remain **UNPROVEN**.

## Independent review fixes

- Rejected backslashes in POSIX archive selections and kept Windows separator support. Added coverage for distinct literal and nested names and strengthened the repeated-separator fixture.
- Capped build sources at 1 MiB each, retained exact fixture checks, and made fact-test errors return a single build diagnostic. Added oversized-source and fact-test error regressions.
- Checked visible scanner-scope prose and added a regression for drift masked by an HTML comment. Documented that the local-only requirement is not enforced for network mounts.

Python execution, test results, distribution output, platform parity, live junction and network-mount behavior, downstream extraction, and agent-host prompt-injection behavior remain **UNPROVEN**.
