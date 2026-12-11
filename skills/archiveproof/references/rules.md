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
- R004 applies to setuid, setgid and world-writable bits, and any execute bit on regular data members. Directory search bits are permitted. Only R004 can be suppressed and suppressed findings remain visible.
- R005 applies to input bytes, declared expanded bytes, TAR stream bytes, and ratios. ZIP uses validated declared sizes and per-member and aggregate ratios. Zero expanded bytes over zero compressed bytes has no ratio finding. Positive expansion over zero compressed bytes exceeds the ratio. Gzip TAR uses stream expansion relative to input file bytes.
- R006 applies above the configured member count. Structural records also count toward the separate parser work budget.
- R007 applies to recognized compression outside the supported variants. Skip unsupported methods and mark the scan incomplete whenever structural inspection is prevented.
