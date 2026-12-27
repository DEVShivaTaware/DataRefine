# Phase 19 retail workbook recovery

## What happened

During the Phase 19 preservation comparison on 21 December 2026, the production workbook failed ZIP validation. Its recorded last-write time was 07:17:16 local time (IST). The CLI correctly blocked acquisition due to an existing source identity mismatch. Raw and processed CSV hashes still matched their established identities.

| Workbook state | Bytes | SHA-256 |
| --- | ---: | --- |
| Pre-Phase 19 baseline and restored original | 45,622,278 | `bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980` |
| Damaged copy | 84,478,780 | `993b704523cca0d2737598b7524786dafde436e13a0a25107a1fda1edd9d1b51` |

## Cause and confidence

The bytes show a lossy binary-to-text rewrite. The following in-memory experiment on the verified original reproduced **every byte** of the damaged file, including its length and SHA-256. It reads the source as bytes and never saves the transformed data.

```python
text = original_bytes.decode("utf-8", errors="replace")
text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")
reproduced = text.replace("\u2028", "").replace("\u2029", "").encode("utf-8")
assert reproduced == damaged_bytes
```

The damaged file contained 19,629,409 encoded replacement characters and 335,036 CRLF pairs. Every CR and LF was paired. UTF-8 replacement plus newline normalization alone left 12 extra bytes. Omitting one Unicode line separator and three paragraph separators accounted for those remaining bytes. The ZIP prefix survived but the archive was unreadable. Replacement characters lose information permanently. Reversing line endings cannot reconstruct the original.

This establishes a reproducible mechanism. The particular writer, workflow and event sequence remain unknown. The last-write timestamp does not identify a process. Access to Windows Security object-access events was denied. No matching writer was established from project logs. No privileges or auditing settings were changed.

Review of the relevant paths found binary streaming in acquisition and generic capture, read-only workbook parsing, byte-preserving isolated copies, and checksum checks before retail publication. No project path reviewed explained the text rewrite. This review cannot rule out a separate tool, editor, automation or external process.

## Recovery and verification

The user authorized restoration of this workbook only. The damaged file was copied byte-for-byte to ignored local recovery storage and independently hashed before replacement. A separate [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) archive supplied a workbook matching both the pre-phase digest and the recorded acquisition metadata. The expected hash is the project's prior fingerprint, not a published UCI checksum.

Under the existing pipeline lock, the verified binary was copied to a fresh file in the destination directory, flushed and synced. The candidate, backup and still-damaged destination were checked again. A single same-directory replacement installed the verified bytes. The recovery copy and damaged backup remain separate in ignored storage. No source conversion, production loading, report regeneration or migration was performed.

The restored workbook passed checksum, ZIP member CRC, sheet-name, eight-column header and acquisition identity checks. CLI doctor reported the source ready and status validated acquisition reuse. Production comparisons before and after the replacement included both CSV hashes, all report file hashes, the 40 declared report digests, the profiling supplement, analytical load identity, schema column signature, analyst grants and ordered binary readback fingerprints for all five application tables. The database retained 1,067,371 transactions and an exact signed amount of £19,287,250.568. The pipeline lock, migration files, license, ECharts notices, launcher and desktop shortcut retained their fingerprints.

## Prevention and regression coverage

- Treat XLSX as a ZIP binary throughout copying, backup and restoration. Keep data and recovery folders outside text formatting, encoding cleanup and line-ending normalization jobs. Git ignore rules alone cannot prevent a local write.
- Verify the expected SHA-256 before accepting any replacement. A readable ZIP or an unchanged size alone cannot establish identity. Preserve the damaged copy and escalate unexpected differences instead of regenerating the reference metadata.
- The acquisition tests use temporary synthetic workbooks to exercise byte-preserving capture and preview, rejection of this text-rewrite pattern without overwriting an existing CSV, and rejection of a same-size readable ZIP with a modified comment.
- Run `.\.venv\Scripts\python.exe -m pytest -q tests/test_acquisition.py` and inspect both `doctor` and `status` output for source warnings. Successful command exit alone was insufficient to diagnose this incident. The tests guard application behavior and cannot stop an independent program from editing a file.

## Final checks

Streaming each restored worksheet to the end with cached dimensions reset confirmed 525,461 nonempty records on Year 2009-2010 and 541,910 on Year 2010-2011, excluding headers. The workbook digest matched again after reading. The complete test suite including isolated PostgreSQL passed 356 tests in 143.53 seconds with two host symlink skips and zero failures. Ruff and pip check passed. The production fingerprint comparison was repeated after the suite and matched the pre-restoration snapshot.


## Phase 20 desktop settings and health

System Health → Verify integrity streams the original workbook as binary and compares its SHA-256 with acquisition metadata. Quick check only checks availability and size. A mismatch requires investigation and separate explicit approval for restoration. A synthetic mismatch produced a review state during Phase 20. The production ZIP passed CRC checks before and after verification.

## Phase 21 prevention review

The recorded byte reconstruction still explains the transformation. No new evidence identifies a process or user responsible. The verified original was read as binary for SHA-256 and ZIP member CRC verification. The cold benchmark used a separate copy and live monitoring used a separate CSV. No production restoration was performed. Capture tests reject self-replacement, changing input and simulated low capacity. Workbook relationship tests include alternative quoting and encoded attributes. None of these controls can protect against an independent editor saving binary data as text.
