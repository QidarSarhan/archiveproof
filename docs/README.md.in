# ArchiveProof

<p align="center"><img src="docs/banner.svg" alt="ArchiveProof banner"></p>

[العربية](README.ar.md)

**Catch unsafe archive entries before CI unpacks them.** ArchiveProof reads one ZIP, TAR or wheel without extracting it and reports each policy finding with a rule ID and an exit code. It checks structure only, so a clean result says nothing about what the packaged files do.

The CLI and the explicitly invoked Agent Skill require Python 3.11 or later and use only the standard library.

## Install the CLI

**ArchiveProof is not on PyPI.** Activate a virtual environment and install the tagged release from GitHub. This needs Git. From a trusted checkout, use `python -m pip install .` instead.

```sh
python -m pip install "git+https://github.com/QidarSarhan/archiveproof@v0.4.0"
archiveproof scan dist/app.zip
```

Replace `dist/app.zip` with your own file. Exit 0 means that no rule was broken. To see which entry a finding is about, add `--show-names`.

A tag can be moved. To pin the exact code, replace the tag in that command with the full commit SHA shown on the [releases page](https://github.com/QidarSarhan/archiveproof/releases). The build requires setuptools 77 or later. The CLI has no third-party runtime dependencies. You can replace `python3 -I skills/archiveproof/scripts/archiveproof.py` in the examples below with `archiveproof`. For isolated imports, use `python -I -m archiveproof`.

## Install the Agent Skill

```bash
npx skills add QidarSarhan/archiveproof
```

[![skills.sh](https://skills.sh/b/QidarSarhan/archiveproof)](https://skills.sh/QidarSarhan/archiveproof)

## Synthetic demo

From the product root, run the flagged and baseline stages separately. On Windows, use `py -3 -I` in place of `python3 -I`.

```sh
python3 -I skills/archiveproof/scripts/archiveproof.py demo
python3 -I skills/archiveproof/scripts/archiveproof.py demo --stage baseline --json
```

Both fixtures contain the same fictional text in `sample.txt`. The flagged ZIP has world-writable Unix mode bits and is expected to report R004 at entry 0 and exit 4. The baseline ZIP has mode 0644 and is expected to report a complete scan with no findings and exit 0. We verified both results on Windows with Python 3.14.6. [Recorded output](docs/demo/archiveproof-output.txt)

## Scan a release artifact

First build your application and place its ZIP at `release/bundle.zip`. A fresh checkout does not include this file. Run `explain` independently of the build.

```sh
python3 -I skills/archiveproof/scripts/archiveproof.py scan --root release --json -- bundle.zip
python3 -I skills/archiveproof/scripts/archiveproof.py explain R004
```

Use a local root you control, with trusted ancestors and no concurrent untrusted writers. Exit 0 means the scan completed with no unsuppressed findings under the selected policy. Policy blocks exit 1–7. Input, usage and internal errors exit 253, 254 and 255 respectively. The scanner creates no extracted files. [GitHub Actions and GitLab CI examples](docs/ci.md)

## GitHub Action

CI runs this action on Linux, Windows and macOS. The step needs Bash and Python 3.11+ available as `python`. Run it after the build creates `release/` and before unpacking or publishing.

```yaml
- name: Check release archives
  uses: QidarSarhan/archiveproof@v0.4.0
  with:
    root: release
    files: "*.zip"
```

The action scans each matching path once and writes a job summary. It fails if a pattern matches nothing, a scan is blocked or incomplete, or an error occurs. See the [CI guide](docs/ci.md#github-actions) and [Known limitations](skills/archiveproof/references/limits.md#known-limitations).

A tag can be moved, so use the release's full commit SHA to pin the exact code.

See how to build and check [Python distributions](examples/python-release.yml) or [an npm tarball](examples/npm-pack.yml).

**If a result looks wrong**, [open an issue](https://github.com/QidarSarhan/archiveproof/issues/new/choose) and describe how the archive was made. Do not attach a private file. In the CLI, `--allow-rule R004` accepts permission findings. The other rules have no override.

**0.2.1 is a security release.** Versions 0.1.0 and 0.2.0 could pass two kinds of crafted archive that some extractors unpack outside the target folder. See the [changelog](CHANGELOG.md).

## What changed in 0.2.0

- Executable files now pass R004 unless they also have setuid, setgid or world-writable bits. To restore the previous check, add `--deny-exec` before `--` in the scan command. `--allow-rule R004` still waives all R004 findings.
- R005 now checks ratios only above 1 MiB of expansion, separately for each ZIP member, the running ZIP total and the gzip TAR stream. The default limit rose from 10 to 100. `--max-ratio 10` tightens the ratio above that threshold. The 2 GiB absolute limit still applies at every size.
- Local PAX timestamps, user and group names and IDs, and comments are validated and ignored. Path and link overrides still apply. Size overrides, sparse metadata and unknown keys remain unsupported.

In an agent host, explicitly request “Use $archiveproof to run the demo,” “Use $archiveproof to scan this selected release archive,” or “Use $archiveproof to explain R004.”

**What we checked.** On 22 December 2026, 0.2.1 scanned [89 current release files](docs/release-scan-2026-12-22.md) from 55 well-known PyPI and npm projects with default settings, and all 89 passed. The same files passed again with 0.4.0 on 28 December. The test suite also blocks crafted path traversal, duplicate, link, setuid and oversized-expansion archives. CI runs on Linux, Windows and macOS. The [comparison with GNU tar, `unzip` and `extract-zip` 2.0.1](skills/archiveproof/references/limits.md#known-limitations) covered only the two cases fixed in 0.2.1. We have not tested the skill inside individual agent hosts.

Repository: https://github.com/QidarSarhan/archiveproof. Apache-2.0 licensed. No trademark search has been done for the name. [CLI contract](skills/archiveproof/references/input-format.md) · [Rules](skills/archiveproof/references/rules.md) · [Limits](skills/archiveproof/references/limits.md) · [Report schema](skills/archiveproof/docs/schema.json)
