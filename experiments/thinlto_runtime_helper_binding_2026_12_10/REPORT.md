# ThinLTO runtime helper binding — saved RPM evidence and two exact re-links

**T3 PASS for the stated static and re-link investigation; performance and product ABI remain NOT_TESTED.** No RPM was rebuilt, no LLVM core source or platform macro was changed. Earlier ThinLTO A/B inputs and ELF records were reused.

## Auditor correction

The earlier auditor classified compiler runtime changes using `DT_NEEDED` and version-name sets. That misses a new dynamic import when `libgcc_s.so.1` was already needed. [Auditor v2 patch](../overnight_2026_12_10/audit_qb_thinlto_v2.patch) adds `.dynsym` UND helper comparison and emits `RUNTIME_HELPER_IMPORT_CHANGED` with `CHANGED_REVIEW_REQUIRED`, regardless of `DT_NEEDED` equality. The patch dry-runs cleanly against the saved auditor; the standalone [paired-record scanner](../overnight_2026_12_10/runtime_helper_audit_v2.py) was run on preserved raw records. GStreamer positive/negative samples were 111/46 ELF; Dali3 positive/negative samples 5/5. The versioned `__aeabi_*@GCC_3.5` changes are real ABI binding changes even where the NEEDED list is unchanged.

| Saved package pair | Paired ELF | ELF with changed helper imports | Added UND helper entries | Removed | `.text` delta in affected ELF, B |
|---|---:|---:|---:|---:|---:|
| GStreamer | 157 | **111** | **354** | 0 | −110,612 |
| Dali3 | 10 | 5 | 18 | 0 | −114,136 |
| HarfBuzz | 8 | 2 | 8 | 0 | −95,560 |
| FFmpeg | 7 | 7 | 67 | 0 | +21,632 |
| libpng | 1 | 1 | 1 | 0 | +5,704 |
| json-c | 1 | 1 | 5 | 0 | −48 |
| libwebp | 11 | 6 | 15 | 0 | +59,944 |
| RE2 | 1 | 0 | 0 | 0 | 0 |
| nsjail | 3 | 0 | 0 | 0 | 0 |
| libphonenumber | 2 | 0 | 0 | 0 | 0 |
| Historical LWE | 16 | 4 | 14 | 0 | +22,576 |

Each row is its own saved A/B; the numbers must not be summed into image savings. [Full symbol distribution and paired counts](../overnight_2026_12_10/T3_ALL_PAIRS_SUMMARY.json) includes the remaining `.text` changes. The GStreamer 46 unaffected ELF gained 1,252 B of `.text`, so the net for all 157 was −109,360 B. This association alone does not measure how much of the decline came from ThinLTO's cross-module optimization.

## Direct byte evidence from the actual runtime archive

The Baseline GBS root's GCC 14.2.0 `libgcc.a` SHA-256 is `da79f0c5f62aee109eb85fbef8a3881fa38a33bd035d63dc176d223bee8c9fda`. The scanner read six division-helper members and searched only PT_LOAD executable file bytes of all 157 same-hash-verified ELF pairs. The `_udivmoddi4.o` **256 B** `.text` member has no `.text` relocation and appeared exactly once in **99 Baseline ELF**, all within the 111 with new helper imports, and in **zero Candidate ELF**. Its `__udivmoddi4` symbol occupies **254 B**; thus at least **25,146 B** of precisely matched function bytes disappeared. That is 22.99% of the GStreamer net `.text` decrease when used solely as a comparison ratio; alignment and other code changes prevent treating it as a complete additive decomposition. The 32-bit `_udivsi3.o`, `_divsi3.o` and several other members have relocations and did not match as complete raw member blobs; **zero exact matches is not evidence that their code is absent**. [Member scan summary](../overnight_2026_12_10/T3_EXACT_MEMBER_SUMMARY.json) preserves sizes and hashes; the per-ELF raw scan stays local.

## One-variable linker confirmations

The saved Candidate root and actual `ld.lld` argv were replayed serially under the same isolated root for two DSO. In each case R0 changed only the output path and reproduced the original unstripped DSO SHA-256 exactly. R1 added `--undefined=__aeabi_uidivmod` plus diagnostic `--why-extract`. `--why-extract` reports extraction of `libgcc.a(_udivsi3.o)` and `_dvmd_lnx.o`; the `__aeabi_uidivmod@GCC_3.5` UND import disappeared.

| Target | R0 SHA exact | R0→R1 `.text` | R0→R1 ELF bytes | Helper import |
|---|---|---:|---:|---|
| `libgstaudiobuffersplit.so` | YES | 10,664→11,308 (+644 B) | 85,120→86,624 (+1,504 B) | present→absent |
| `libges-1.0.so.0.2411.0` | YES | 449,476→450,124 (+648 B) | 2,998,312→2,999,932 (+1,620 B) | present→absent |

Actual linker SHA-256 was `16ca0f9ba691a4cd96e61bed60b3655dad146293b89a58778b61a6f58bf8309d`. [Sanitized replay identities and outcomes](../overnight_2026_12_10/T3_RELINK_SUMMARY.json) bind the evidence. The two re-links establish a **binding mechanism**, not a full 157-ELF counterfactual. They do not prove that every `.text` byte saved by ThinLTO was helper migration.

## Platform decision

Option A is to accept shared helper binding only after recording imported helper names and `GCC_3.5` availability in the ABI ledger and testing critical 64-bit division paths on ARM. Option B is a separately reviewed LLD prototype that prefers an available static archive definition for LTO-generated runtime libcalls; it requires full LLD regression and paired re-link evidence before any platform use. This investigation does **not** change the current default-off ThinLTO configuration. PLT-call cost, real ARM CPU time, PSS, plugin behavior and full EHABI semantics are **NOT_TESTED**. Do not report the GStreamer `.text` reduction as pure cross-module optimization or as a system-memory gain.
