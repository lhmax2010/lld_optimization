# RT2a retry — ARM division helper microbenchmark

**Status: PASS (E5 for bounded device microbenchmark only).** The earlier connection failure in `REPORT.md` remains a separate historical BLOCKED attempt. This retry used only the authorized `<device>`. The device was idle at admission: three load averages were 0.14/0.13/0.12, with approximately 6.72 GiB MemAvailable, no competing experiment process, and stable boot ID. It ran Tizen 11 headed ARMv7l, Linux 6.12.80, 4 KiB pages; `/proc/cpuinfo` reported `idiva idivt`. Original SDB UID was 5001. The three admission records are retained only on local NVMe (SHA-256: `5cec41be16e626be39d4228762adcc987d18e4cee6878d63938f7a0e8727a7aa`, `714a08979e0f9cf65d1eede581d1180a040d4b2e26b7c3e7eca976afdaa664b0`, `8e8c6ce71f705deb1aabb6411350941d0419eb20e11dfd0b0b60b9cd6020b2a3`). Final state and cleanup are recorded after all three RT2 subtasks.

## Build and code identity

The checked-in `rt2a_div_bench.c` was compiled with the saved Tizen Clang 22.1.8 and LLD in an existing isolated read-only build root. Common flags: `-Os -fno-lto -march=armv7-a -mthumb -mfpu=neon -mfloat-abi=softfp -fstack-protector-strong`. S and D used the **same object**. D added only `-Wl,--push-state,--as-needed,-lgcc_s,--pop-state` at link. H added only `-mhwdiv=arm,thumb` at compile. All variants retained `-z relro -z now`. Compiler SHA-256: `a4503090eb8ae65bf9a26778cfb38d962b2ce719c79ed5385a888940835cf92a`; LLD SHA-256: `16ca0f9ba691a4cd96e61bed60b3655dad146293b89a58778b61a6f58bf8309d`.

| Variant | Executable SHA-256 | Code evidence |
|---|---|---|
| S, local helper | `ab68b03018e734b51a60b89d1822bd53c9b79d312c149698570bbfadb8d6b13b` | Direct `bl __udivsi3`, `bl __divsi3`; 64-bit `__aeabi_uldivmod`. |
| D, shared helper | `3ef22da3a26ba609c9b9ab016f565d7d312498109a52f96f75c54c7369349ecb` | `blx __aeabi_uidiv@plt`, `blx __aeabi_idiv@plt`, `blx __aeabi_uldivmod@plt`; `LD_DEBUG=libs` found target `libgcc_s.so.1`. |
| H, hardware divide | `83d741c2e3afad0e0ee6de1b977aafdab15a1d3c52ae0236ba10f67fa4d6801e` | `udiv` and `sdiv` decoded with `llvm-objdump --mattr=+hwdiv`; 64-bit still uses helper. |

All uploaded files matched these hashes on the device. Three smoke runs had identical output checksum. Each variant used one division per timed loop iteration on a runtime-generated fixed operand table. Thus the numbers include loop and load overhead, and do not isolate one instruction's latency.

## Measured results

The script ran 11 alternating pairs for S/D and 11 for S/H, pinned to CPU1, with 1 million iterations per run; the first pair of each comparison was discarded. Ten measured pairs remain for each comparison. All 44 runs exited normally and had identical arithmetic checksums. The table gives median ns/iteration and paired candidate/S ratio. Brackets are exploratory 95% percentile-bootstrap intervals for the **paired median ratio** (10,000 resamples, seed 12010); no formal device-wide non-regression claim follows from these intervals.

| Division | S median | D median | D/S ratio [95% CI] | H median | H/S ratio [95% CI] |
|---|---:|---:|---:|---:|---:|
| 32-bit unsigned | 59.353 | 59.696 | 1.007 [0.981, 1.048] | 6.320 | 0.105 [0.104, 0.122] |
| 32-bit signed | 61.412 | 61.663 | 1.004 [1.002, 1.010] | 6.311 | 0.103 [0.100, 0.118] |
| 64-bit unsigned | 302.798 | 304.762 | 1.007 [1.006, 1.029] | 305.711 | 1.010 [1.007, 1.014] |

The unsigned 32-bit shared-helper difference is **无法区分** from noise by this paired interval. Small signed/64-bit differences should not be treated as a GStreamer workload result. CPU1 frequency sampled before/after each process ranged from 1.0 to 1.5 GHz and temperature from 37.0 to 39.9 °C; no thermal shutdown or crash was observed, but frequency variation limits small-effect interpretation. `rt2a-summary.json` contains medians, IQRs, min/max, paired deltas and intervals for every metric. Raw run CSV SHA-256: `45d942677d214e83c2fa7a91939d85b003bcee21eb65a53c129edc3a923dabfb`; full local run log SHA-256: `d1726d2c3767a0f3a615ee00ce337b17dfbee4ace215e11d774b8f899d481ad4`.

## Gate interpretation and scope

Clang 22.1.8 rejected the attempted `-march=armv7-a+idiv` spelling. The supported `-mhwdiv=arm,thumb` enables the same target feature while leaving the base ARMv7-A/Thumb-2 architecture and softfp ABI unchanged. The device explicitly advertises both divide features, and disassembly confirms generated `udiv`/`sdiv`; this is the closest literal implementation of the H condition. H is a mechanism test, **not** permission to change the platform ISA baseline.

The existing G1/D6 results count helper imports and affected ELF, not dynamic call frequency. They cannot identify how many helper calls are on a hot path. This test establishes per-loop behavior only; it cannot establish GStreamer, system PSS, or TV product benefit. No HQ or matrix file was modified.
