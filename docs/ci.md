# Gate a release archive in CI

These examples assume ArchiveProof is checked out and the existing build produces `release/bundle.zip` before the scan. Use a user-controlled local root without concurrent untrusted writers. Keep the scanner exit status intact so the existing unpack step can proceed only after exit 0. Output remains in the job log.

## GitHub Actions

Add the scan step after your existing build step in a job with a Python 3.11 interpreter.

```yaml
- name: Check release archive structure
  run: python3 -I skills/archiveproof/scripts/archiveproof.py scan --root release --json -- bundle.zip
```

Keep the job's default success condition for the subsequent unpack step.

## GitLab CI

Add the scan command directly after your existing build commands in the same job's `script` list. Use a runner with a Python 3.11 interpreter.

```yaml
script:
  - python3 -I skills/archiveproof/scripts/archiveproof.py scan --root release --json -- bundle.zip
```

Keep the job's default failure handling so a nonzero scanner exit fails the job. Put a subsequent unpack job after this gate with the default success condition and pass it the same artifact.

A completed policy pass exits 0. Exits 1–7 indicate a policy block and exits 253–255 indicate errors. [CLI and report contract](../skills/archiveproof/references/input-format.md)

This repository's own CI runs the scanner's test suite, not these two example jobs. Try the step in your own pipeline before you rely on it.
