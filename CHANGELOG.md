# Changelog

## 0.2.0

- Local PAX headers now accept and ignore validated `mtime`, `atime`, `ctime`, `uname`, `gname`, `uid`, `gid` and `comment`. Path and link overrides still apply. Size overrides, sparse metadata and unknown keys still fail.
- R004 now allows execute bits by default. It still blocks setuid, setgid and world-writable entries. Use `--deny-exec` to restore the previous regular-file check. `--allow-rule R004` still suppresses every R004 finding.
- R005 raises the default ratio limit from 10 to 100 and checks ratios only above 1 MiB of expansion per ZIP member, running ZIP total or gzip TAR stream. `--max-ratio` can lower the limit but cannot remove the threshold. Absolute size limits are unchanged.
- TAR files whose long names were cut right after a slash in the 100-byte header field are accepted when the PAX path confirms the cut. Other files with a trailing slash still fail.

## 0.1.0 (initial release)

- Scaffold product metadata and freeze the scan contract, rule catalog, parser budgets, and report schema.
