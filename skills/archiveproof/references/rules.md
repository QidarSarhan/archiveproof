# Rule catalog

| Rule | Severity | Exit | Fixed detail |
| --- | --- | ---: | --- |
| R001 | high | 1 | Member path is rooted, drive-qualified, or escapes the virtual root. |
| R002 | medium | 2 | Member path collides with another member or conflicts with a file prefix. |
| R003 | high | 3 | Member is a symbolic or hard link. |
| R004 | medium | 4 | Member has disallowed permission bits. |
| R005 | high | 5 | Input size, expanded size, or expansion ratio exceeds policy. |
| R006 | medium | 6 | Member count exceeds policy. |
| R007 | low | 7 | Archive uses disallowed compression. |

- R001 checks raw names and normalizes both separator forms lexically under a virtual root. Rooted, drive, UNC, device and root-escaping paths block.
- R002 checks duplicates, Unicode NFC and case-fold aliases, and file/directory prefix conflicts across hosts. Ambiguous platform names are input errors.
- R003 applies to all symbolic and hard links, including links with in-root targets. Never follow targets.
- R004 blocks setuid, setgid and world-writable bits on any member. With `--deny-exec` it also blocks any owner, group or other execute bit on a regular file. Directory search bits are permitted. Only R004 can be suppressed. Suppressed findings remain visible.
- R005 always checks absolute input size, declared expansion and TAR stream size. It checks ratios only when expanded bytes exceed 1 MiB at the scope being checked. ZIP uses declared sizes for each member and the running total independently. Gzip TAR compares stream bytes with input file bytes. Above the threshold, a ratio greater than the limit (default 100) or zero compressed bytes triggers R005.
- R006 applies above the configured member count. Structural records also count toward the separate parser work budget.
- R007 applies to recognized compression outside the supported variants. Skip unsupported methods and mark the scan incomplete whenever structural inspection is prevented.
