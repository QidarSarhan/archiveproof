# Gate release archives in CI

Scan the exact artifacts you intend to unpack or publish, after the build and before either operation. Use a local directory you control, with trusted ancestors and no concurrent untrusted writers. Keep the artifacts unchanged between the scan and their use. A pass covers archive structure only.

## GitHub Actions

CI runs this action on Linux, Windows and macOS. Review the [known limitations](../skills/archiveproof/references/limits.md#known-limitations) before using this action. This example assumes your build creates `release/` with one ZIP and at least one wheel. List only what your build makes, because every pattern must match. The runner needs Bash and Python 3.11 or later on PATH as `python`. The composite action uses the bundled scanner, installs nothing, needs no secrets and makes no network requests.

```yaml
permissions:
  contents: read

jobs:
  release:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          persist-credentials: false
      # Run your build here to populate release/.
      - name: Check release archives
        uses: QidarSarhan/archiveproof@v0.3.1
        with:
          root: release
          files: |
            bundle.zip
            wheels/**/*.whl
          deny-exec: "true"
      # Unpack or publish the scanned files here, only on success.
```

A tag can be moved. To pin the exact code, use the full commit SHA of the release in place of the tag. To run a trusted local checkout, point `uses` at its directory. Relative roots still start at the workspace. Do not run a copy of the action supplied by an untrusted build. Keep the default success condition on later steps and leave `continue-on-error` off for the gate.

- **`files`** is required. Put one relative name or glob on each line. Blank lines are ignored. Spaces and single quotes are literal, so omit shell quoting. Leading dashes are safe. Use `/` or `\` between components. Use `*`, `?` or bracket patterns within a component and `**` for recursive matches. Matching is case-sensitive on every platform, so `*.zip` skips `report.ZIP`. Hidden files can match. Absolute paths, drive prefixes and parent traversal are rejected.
- **`root`** defaults to `.`. Choose a local directory. The action does not descend through symbolic links or junctions.
- **`deny-exec`** defaults to `"false"`. Set it to `"true"` to block regular archive members with any Unix execute bit under R004.

Matches are combined across lines, sorted and scanned once per relative path. Every pattern must match at least one file. A pattern that matches nothing fails the step and is named in the log, while the other matches are still scanned. A folder that matches the last part of a pattern also fails the step. A newline separates patterns, so use a glob to select a filename containing a newline. The scanner rejects control characters and double quotes in filenames. Such matches fail as incomplete and appear escaped on a single line.

Each archive gets one log line and a corresponding job summary entry with status, completeness, scanner exit code, path and any rule IDs or error. The step fails for a block, error, incomplete scan, invalid input or a pattern without a match. It keeps scanning after a blocked archive. The `results` output contains the log lines as a JSON array. The checkout CI job checks that the baseline passes and only the flagged archive is blocked by R004 in the mixed selection.

See the complete workflows for [Python distributions](../examples/python-release.yml) and [npm tarballs](../examples/npm-pack.yml).

**Python builds on Windows.** In our test, a source distribution (`sdist`) built on Windows contained entries that anyone could write to. R004 blocks archives with these world-writable permissions by default. Build releases on Linux, or, if you accept all R004 findings for that archive, run the CLI with `--allow-rule R004` before `--`. The GitHub Action has no override for R004.

### Run the scanner directly

To check a single artifact without the composite action, add this step after the build in a trusted ArchiveProof checkout with Python 3.11 or later. Keep the default success condition for the unpack step.

```yaml
- name: Check release archive structure
  run: python3 -I skills/archiveproof/scripts/archiveproof.py scan --root release --json -- bundle.zip
```

## GitLab CI

With Python 3.11 or later and the ArchiveProof checkout available, append this command to the same job's build script.

```yaml
script:
  - python3 -I skills/archiveproof/scripts/archiveproof.py scan --root release --json -- bundle.zip
```

Keep the default failure handling and pass the same artifact to the subsequent unpack job. A completed policy pass exits 0. Exits 1–7 indicate a policy block and exits 253–255 indicate errors. See the [CLI and report contract](../skills/archiveproof/references/input-format.md).
