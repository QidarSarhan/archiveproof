# Format boundaries and budgets

| Suffix | Container |
| --- | --- |
| `.zip`, `.whl` | Single-disk ZIP with stored or deflated members |
| `.tar` | Plain TAR |
| `.tar.gz`, `.tgz` | Gzip TAR |

Match suffix case-insensitively and require the matching container. Wheel handling covers ZIP structure. Nested archives are opaque members. ZIP64, encrypted and split ZIP, self-extracting ZIP prefixes, TAR sparse metadata, special entries, and unrecognized extensions are input errors. TAR header support covers V7 and ustar regular files, directories and link records, plus bounded local PAX path/linkpath and GNU long-name/long-link records. Other extension records or keys are unsupported. Recognized excluded compression such as ZIP bzip2/LZMA or bzip2/xz TAR reports R007. An incomplete structural inspection sets completeness to false.

The ZIP reader requires a contiguous set of local records starting at byte zero, followed by the central directory and one unambiguous end record. It accepts matching 32-bit data descriptors with or without a signature. It treats NTFS timestamps, extended timestamps, and Unix owner IDs as opaque extra fields and rejects duplicate or other extra fields, including alternate-name and ZIP64 metadata. It rejects the 65,535 entry-count marker as a ZIP64 boundary. ZIP member names use UTF-8 when flagged and CP437 otherwise.

The TAR reader accepts V7, POSIX ustar, and GNU header signatures, with UTF-8 names and unsigned header checksums. Mode and size fields use octal. Local PAX and GNU extensions apply to the following member and may not repeat a key. Member data is discarded in bounded reads. The reader requires zero member padding, two zero end blocks, and only full zero blocks thereafter. It charges end and trailing blocks to the structural budgets. Gzip accepts one member and verifies its CRC and size trailer when scanning reaches the end. The reader reports R007 for matching bzip2 magic with .tar.bz2, .tbz or .tbz2, and matching xz magic with .tar.xz or .txz.

Policy defaults are 2,147,483,648 bytes, expansion ratio 10, and 1,000,000 members. Apply size to input bytes, declared expansion, and actual TAR stream bytes including headers and padding.

| Fixed parser budget | Maximum |
| --- | ---: |
| ZIP central directory bytes | 16,777,216 |
| Cumulative structural metadata bytes per scan | 67,108,864 |
| TAR extension payload bytes per record | 65,536 |
| Raw member name or link target bytes | 4,096 |
| UTF-8 bytes per decoded or canonical name or target | 4,096 |
| Structural records per scan | 2,000,000 |
| Distinct canonical path prefixes per scan, including full member paths | 100,000 |
| Findings per scan, including suppressed findings | 10,000 |
| TAR stream bytes requested per read | 65,536 |

Count ZIP directory records before library materialization. Count metadata across ZIP headers, directory records and trailers, and across TAR headers and extension payloads and their padding. Count structural records even when they are excluded from the member total. Count each nonempty canonical path prefix once across the scan. Check budgets before allocation or append. Exceeding a fixed parser budget is an incomplete input error and preserves findings already observed. Policy size, ratio, and member count violations use R005 and R006.

Parser enforcement, resource usage, format compatibility, and operating limit suitability are **UNPROVEN**. ZIP payload integrity and CRC, wheel metadata validity, and downstream extractor behavior are outside the scan contract.

## Operating scope

Use an explicitly selected, user-controlled local root without concurrent untrusted writers. File opening checks path containment, links, reparse attributes and descriptor metadata before scanning. The demo uses this same input path for its two bundled ZIPs and applies the default policy. It writes no files. Windows/POSIX parity, agent-host operation and downstream extraction behavior are **UNPROVEN**.
