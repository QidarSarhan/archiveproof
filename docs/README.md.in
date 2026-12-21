# ArchiveProof

<p align="center"><img src="docs/banner.svg" alt="ArchiveProof banner"></p>

ArchiveProof v0.1.0 is a CLI and explicitly invoked Agent Skill for checking the structure of one ZIP, TAR, or wheel before a separate CI unpack step. The CLI targets Python 3.11 and uses the standard library.

[العربية](README.ar.md)

## Quick install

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

Both fixtures contain the same fictional text in `sample.txt`. The flagged ZIP has world-writable Unix mode bits and is expected to report R004 at entry 0 and exit 4. The baseline ZIP has mode 0644 and is expected to report a complete scan with no findings and exit 0. Demo execution and the 60-second design target are **UNPROVEN**. [Expected transcript](docs/demo/archiveproof-output.txt)

## Scan a release artifact

First build your application and place its ZIP at `release/bundle.zip`. A fresh checkout does not include this file. Run `explain` independently of the build.

```sh
python3 -I skills/archiveproof/scripts/archiveproof.py scan --root release --json -- bundle.zip
python3 -I skills/archiveproof/scripts/archiveproof.py explain R004
```

Use a user-controlled local root without concurrent untrusted writers. Exit 0 means the scan completed with no unsuppressed findings under the selected policy. Policy blocks exit 1–7. Input, usage and internal errors exit 253, 254 and 255 respectively. The scanner creates no extracted files. [GitHub Actions and GitLab CI examples](docs/ci.md)

In an agent host, explicitly request “Use $archiveproof to run the demo,” “Use $archiveproof to scan this selected release archive,” or “Use $archiveproof to explain R004.”

Python execution, parser behavior, platform and agent compatibility, and default limit suitability are **UNPROVEN**. Repository: https://github.com/QidarSarhan/archiveproof. Apache-2.0 licensed. Name clearance is **UNPROVEN**; this is not a trademark search. [CLI contract](skills/archiveproof/references/input-format.md) · [Rules](skills/archiveproof/references/rules.md) · [Limits](skills/archiveproof/references/limits.md) · [Report schema](skills/archiveproof/docs/schema.json)
