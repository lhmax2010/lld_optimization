# D1 — same-name function body comparison across DSOs

**Status: PARTIAL. Evidence E1 for exact SHA and function bytes; E2 for symbolized ARM disassembly normalization.** This bounded read-only test compares the frozen Baseline 1247737 TFLite pair and, with the same method, gRPC secure/unsecure. No build, relink, package rewrite, device operation, or runtime test occurred.

## Gate interpretation and method

D7's same-name `st_size` sum was a screening proxy, not a byte proof. The [byte comparator](compare.py) accepts only unique defined dynamic FUNC names with nonzero size, maps each body through file-backed PT_LOAD, verifies each input ELF SHA, and compares raw bytes. It also masks recorded dynamic REL target words when comparing otherwise unequal equal-length bodies. **No function in these pairs passed the relocation-mask-only match.** The [disassembly comparator](classify_pc_relative.py) uses the saved LLVM 22.1.8 ARM `llvm-objdump` (SHA-256 `9cc344eb5b7ebe17447a523f6f5dde4cd7f338a6de8d2248f68f89d973007b2b`) to remove *only* a changed numeric PC target/branch displacement when both disassemblies name the same symbolic target. Other constants and anonymous branches stay unnormalized. For example, both TFLite copies of `AbslInternalMutexYield_lts_20230802` branch to `sched_yield@plt`, but the encoded displacement differs.

Function-size sums can double count aliases. The reported matched-byte values below use **unioned address intervals within each DSO**. Even a matching interval in two libraries does not imply safe sharing, an RPM saving, or a whole-image reduction. The normalized disassembly category is supporting evidence for an address/layout difference, not a proof that all relocations, ABI and runtime effects are identical. The residual class is **UNKNOWN**: it can contain PC-relative layout differences, build-option differences and genuine implementation differences. Unequal function size proves different byte structure, not different behavior.

## Paired results

| Pair | Unique same-name FUNC | Raw-byte exact | Same symbolized PC targets after normalization | Unequal size | Unresolved or unavailable | Unioned exact bytes per DSO | Unioned exact + symbolized bytes per DSO |
|---|---:|---:|---:|---:|---:|---:|---:|
| TFLite inference engine / nnstreamer TFLite filter | 8,294 | 1,665 | 4,097 | 8 | 2,524 | 438,088 | 2,462,288 |
| gRPC secure / unsecure | 12,751 | 954 | 0 | 5 | 11,792 | 20,720 | 20,720 |

The TFLite residual comprises 2,521 unresolved same-size bodies plus 3 without usable disassembly. The gRPC residual comprises 11,792 unresolved same-size bodies. No body is labeled “substantively different” on byte inequality alone. [Input and raw-byte summary](summary.json), [disassembly categories](pc-relative-summary.json), and selected [exact](top20-exact.csv), [symbolic PC-target](top20-pc-target.csv), and [unresolved](top20-unresolved.csv) samples are public. Full per-symbol CSV and four disassemblies stay in local NVMe scratch; their SHA-256 hashes are `6f2f46aa2efe3a888554ddd8076ace9c47fc0874e215f0a9a5558ba0eef5da89` and `a71f2d8029304137c6c7cbdd77e8d7b93bfb5f5cf369804795b1f4dd87125881` for the full comparison and normalized-match lists, respectively.

## Source and owner decision

The frozen RPM identity gives TFLite packages `inference-engine-tflite 0.0.9-0` and `nnstreamer-tensorflow2-lite 2.7.0-0` with **different source VCS identities**. Whether they vendor the *same TensorFlow Lite revision* is **UNKNOWN** without their specs or vendored source manifests. The two gRPC DSOs are both `libgrpc 1.76.0-0` from the same source VCS, but secure and unsecure configurations can legitimately differ. The static result is enough to ask the TFLite owners to inspect common-source and library-sharing options; it is **not** enough to request or quantify a package migration. gRPC's 20,720 exact bytes are too small to justify a shared-library refactor on this evidence. Neither pair has a proven image or PSS saving.

## PM/HQ edit suggestions

Replace D7's 4.64 MB TFLite *name-based proxy* in any decision material with this stronger but incomplete distinction: 438,088 unioned byte-exact function bytes, plus up to 2,024,200 additional unioned bytes whose instructions retain the same symbolized PC targets, with 2,524 functions unresolved. Treat the two categories as different evidence grades and do not add them to unrelated optimization totals. No matrix or HQ file was edited.
