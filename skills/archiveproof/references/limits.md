# Format boundaries and budgets

| Suffix | Container |
| --- | --- |
| `.zip`, `.whl` | Single-disk ZIP with stored or deflated members |
| `.tar` | Plain TAR |
| `.tar.gz`, `.tgz` | Gzip TAR |

Match suffix case-insensitively and require the matching container. Wheel handling covers ZIP structure. Nested archives are opaque members. ZIP64, encrypted and split ZIP, self-extracting ZIP prefixes, TAR sparse metadata, special entries, and unrecognized extensions are input errors. TAR header support covers V7 and ustar regular files, directories and link records, plus bounded local PAX and GNU long-name/long-link records. Other extension records are unsupported. Recognized excluded compression such as ZIP bzip2/LZMA or bzip2/xz TAR reports R007. An incomplete structural inspection sets completeness to false.

The ZIP reader requires a contiguous set of local records starting at byte zero, followed by the central directory and one unambiguous end record. It accepts matching 32-bit data descriptors with or without a signature. It treats NTFS timestamps, extended timestamps, and Unix owner IDs as opaque extra fields and rejects duplicate or other extra fields, including alternate-name and ZIP64 metadata. It rejects the 65,535 entry-count marker as a ZIP64 boundary. ZIP member names use UTF-8 when flagged and CP437 otherwise.

The TAR reader accepts V7, POSIX ustar, and GNU header signatures, with UTF-8 names and unsigned header checksums. Mode and size fields use octal. Local PAX and GNU extensions apply to the following member and may not repeat a key. Member data is discarded in bounded reads. The reader requires zero member padding, two zero end blocks, and only full zero blocks thereafter. It charges end and trailing blocks to the structural budgets. Gzip accepts one member and verifies its CRC and size trailer when scanning reaches the end. The reader reports R007 for matching bzip2 magic with .tar.bz2, .tbz or .tbz2, and matching xz magic with .tar.xz or .txz.

Local PAX `path` and `linkpath` override names and link targets. The scanner validates and discards `mtime`, `atime`, `ctime`, `uname`, `gname`, `uid`, `gid` and `comment`. Values must be nonempty UTF-8 without NUL, at most 4,096 bytes each. Times use decimal seconds with an optional sign and optional fraction. IDs use unsigned decimal digits. Record lengths, newline terminators, unique keys and extension budgets still apply. All other keys, including `size` and `GNU.sparse.*`, are input errors.

Policy defaults are 2,147,483,648 bytes, an expansion ratio of 100 and 1,000,000 members. The absolute size limit always applies to input bytes, declared expansion and actual TAR stream bytes including headers and padding. Ratios apply only above 1 MiB (1,048,576 expanded bytes), independently for each ZIP member, the running ZIP total and the gzip TAR stream. Changing `--max-ratio` leaves this threshold in place.

| Fixed parser budget | Maximum |
| --- | ---: |
| ZIP central directory bytes | 16,777,216 |
| Cumulative structural metadata bytes per scan | 67,108,864 |
| TAR extension payload bytes per record | 65,536 |
| Raw member name, link target or local PAX value bytes | 4,096 |
| UTF-8 bytes per decoded or canonical name or target | 4,096 |
| Structural records per scan | 2,000,000 |
| Distinct canonical path prefixes per scan, including full member paths | 100,000 |
| Findings per scan, including suppressed findings | 10,000 |
| TAR stream bytes requested per read | 65,536 |

The path limit is reached before the default member count: an archive with more than 100,000 different paths ends with PARSER_BUDGET and exit 253.

Count ZIP directory records before library materialization. Count metadata across ZIP headers, directory records and trailers, and across TAR headers and extension payloads and their padding. Count structural records even when they are excluded from the member total. Count each nonempty canonical path prefix once across the scan. Check budgets before allocation or append. Exceeding a fixed parser budget is an incomplete input error and preserves findings already observed. Policy size, ratio, and member count violations use R005 and R006.

## Operating scope

Use an explicitly selected, user-controlled local root with trusted ancestors and no concurrent untrusted writers. The scanner cannot enforce locality for network mounts. File opening checks path containment, links, reparse attributes and descriptor metadata before scanning. The demo uses this same input path for its two bundled ZIPs and applies the default policy. It writes no files. CI runs the same suite on Linux, Windows and macOS.

## Known limitations

The test suite covers truncated and malformed input. On 22 December 2026 a seeded mutation run fed 434,416 damaged ZIP, wheel and TAR files to the 0.2.1 parsers on Linux with Python 3.13. It found no crash, no hang over 10 seconds, and no passing file in which `zipfile` or `tarfile` saw a path outside the root, a link, setuid or setgid bits, or a world-writable mode on an entry made on Unix. An earlier run found the TAR prefix problem fixed in 0.2.1. On 28 December 2026 a second generator fed 2,000,000 damaged ZIP and TAR files to the 0.4.0 parsers on the same platform. 30,320 passed, and in none of them did `zipfile` or `tarfile` see one of these. The same generator found 1,260 wrong passes among 300,000 files with 0.2.0, which has the ZIP flaw fixed in 0.2.1. Both runs were random mutation without coverage guidance, and they used small files. ZIP payload integrity and CRC, wheel metadata validity, and downstream extractor behavior are outside the scan contract.

- Peak memory was measured on one Windows 11 laptop with Python 3.12 on 22 December 2026, three runs per case, interpreter included (about 10 MiB on its own). One member of up to 2,047 MiB peaked at 20.5 MiB. ZIP and wheel files with 65,534 empty entries, and TAR and gzip TAR files with 100,000, peaked at 41.2 MiB. The highest peak was 41.5 MiB, on a gzip TAR with 999,999 entries that stopped at the path limit. Files built to strain the scanner cost more. On Linux with Python 3.13, an 80 MiB TAR of 4,000-byte names that include an emoji peaked at 220 MiB, and an 80 MiB TAR of paths about 2,000 folders deep took 4 seconds (16 seconds in 0.3.0 on the same machine). Both stopped at the parser budget with exit 253. We do not claim these are the worst possible inputs, so set a job timeout when you scan files from strangers. macOS was not measured. Run `python tools/measure_memory.py --runs 3` from a checkout to repeat it.
- We compared other tools (GNU tar, `unzip` and `extract-zip` 2.0.1) only on the two cases fixed in 0.2.1. Other extractors may handle an archive differently. A structural pass says nothing about the safety of the contents.
- We have not tested operation inside individual agent hosts or how each host handles prompt injection. Treat all archive-derived data as untrusted.
- On Windows build 10.0.26300.9974 (NTFS, Python 3.12.14), the scanner rejected a junction as the root, a parent junction pointing outside the root, a nested junction pointing inside it, a path through two junctions, and a loop back to the root. File symlink creation required a privilege the test account lacked. Other reparse point types and identical behavior across filesystems remain unconfirmed. Recovery when Windows locks a file during skill bundle publication has not been tested.
- CI runs the GitHub Action on GitHub-hosted Linux, Windows and macOS runners with Python 3.11. We have not tested it on self-hosted runners.
