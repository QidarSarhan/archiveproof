# CLI and report contract

From the product root, use `python3 -I skills/archiveproof/scripts/archiveproof.py` or `py -3 -I skills/archiveproof/scripts/archiveproof.py` on Windows.

```text
scan [--root DIR] [--json | --ndjson | --quiet] [--max-size BYTES]
     [--max-ratio DECIMAL] [--max-count INT] [--deny-exec] [--allow-rule R004] [--show-names] FILE
demo [--stage flagged|baseline] [--json | --ndjson | --quiet]
explain R001|R002|R003|R004|R005|R006|R007
--version
```

With `--root`, FILE is one local relative path under DIR, and every folder below DIR is checked for links. Without `--root`, FILE can be an absolute or relative path. Its own folder becomes the scan root, and folders above it are trusted. A path that contains `..` is rejected in both cases. Use slashes as separators on POSIX. Backslashes are rejected on POSIX and accepted as separators on Windows. The demo defaults to flagged and uses only the bundled fixtures and default policy. Size and count overrides are positive integers. Ratio overrides are finite positive base-10 decimals written without an exponent. Overrides may only tighten or equal policy defaults.

- `--deny-exec` adds regular-file execute bits to R004. The default checks setuid, setgid and world-writable bits. `--allow-rule R004` suppresses all R004 findings, including those from `--deny-exec`, and keeps them in the report.
- `--show-names` adds a `name:` line after each finding that belongs to one entry. The name comes from the archive, so treat it as untrusted. Characters outside printable ASCII, quotes and backslashes are escaped, and a name longer than 200 characters keeps only its first and last 100. It works with text output only.
- `--max-ratio` accepts values greater than 0 and at most 100 (the default). The limit applies only above 1 MiB of expansion for each ZIP member, the running ZIP total and the gzip TAR stream. `--max-size` applies at every size.

Default output is text. The CLI sets redirected stdout to UTF-8 when the stream supports reconfiguration. Interactive terminals and calls to `main` with an explicit argument list retain the existing encoding. JSON emits one report object. NDJSON emits one flat record per finding with `type: "finding"` followed by one flat report record with `type: "summary"` and no `findings` field. A summary is required even when there are no findings or the scan is partial. Quiet suppresses stdout. Stderr uses fixed diagnostic codes. In text mode, INVALID_USAGE and INVALID_INPUT are followed by one fixed line of advice. For a file whose suffix is not read, that line says the format is not supported. No diagnostic repeats a path or an argument. Usage and configuration failures emit INVALID_USAGE on stderr and exit before a scan report is produced.

Sort by numeric rule ID, then entry index with null first, then fixed detail. By default, reports omit paths, member names and contents, link targets, timestamps, and durations. The format field identifies the reader selected by suffix after the file is opened. It is null if no reader was selected. Recognized excluded TAR compression uses the tar format label. Error is null unless status is error. Entry indices are zero-based or null for archive-level findings.

Exit 0 requires a complete scan with no unsuppressed findings. Exit 1 through 7 is the lowest unsuppressed rule number observed before any early stop. Exit 253 is an input error, 254 is a usage or configuration error, and 255 is an internal error. Errors take precedence over observed findings. Preserve observed findings and set completeness to false on errors and early stops.

The [JSON Schema](../docs/schema.json) defines all record shapes. Ordering and the lowest-observed exit rule also apply across records.
