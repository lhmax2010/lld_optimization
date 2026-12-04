# Independent acceptance checklist

Use the unpacked candidate as the only workflow source. Start with empty output directories and use approved GBS repository, ARM runtime and host LLVM inputs. An approved cache of toolchain/system dependency RPMs may be used. Archive the exact build logs, work directories and primary receipts locally. Record the package checksum, toolchain identities and outcome for each item.

| Validation | Evidence to return |
| --- | --- |
| GBS shared Release | New FFmpeg baseline and evidence RPMs, Release Build ID, closure SHA and real linker response. |
| Google-compatible from source | GBS Entry Training RPM, four original Entry observations, no reported drop, exact source identity, native and projected orders, real optimized RPM, and admission receipt. |
| LLVM-native from source | GBS Temporal Training RPM, four original profraw observations, verified full/phase profdata and profile digests, native and projected BP orders, real optimized RPM, and admission receipt. |
| Functional and layout checks | Independent QEMU 90-frame I420 result per route, exact ordering, same Release closure, Thumb state, ABI/EHABI, Thunk count/bytes, ELF/RPM sizes and static table. |
| Bounded enhancement | Optional N1 GBS replay and functional receipt. Existing candidate-selection evidence determines its experimental status. |
| Offline recomputation | Run the bundled statistics tests. If a new smoke run exists, reanalyze its output directory using `benchmark/dual-h264.py analyze`. |
| Physical-device workflow | On an independently authorized board, verify the loader/codec, two I420 fixtures, cache state and first-frame observer. Run the documented locked native matrix, retain raw samples and verify isolated cleanup. Mark device results unavailable if no device is authorized. |
| Demo and offline tests | Run the two-TU GBS demo and the bundled test suite. |

Use the stage-by-stage commands in [README.md](README.md). To test either route with no files from the other, use separate fresh run directories, each with the shared baseline step. To perform a direct device comparison, run both routes with one shared baseline in one run directory. The comparison commands check that both releases match that baseline.

Record PASS, FAIL or BLOCKED for Google-compatible and LLVM-native separately. Independent acceptance requires both source-to-RPM and functional paths and the bundled offline tests. Keep physical-device availability and redistribution approval as separate outcomes.
