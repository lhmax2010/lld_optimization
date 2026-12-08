# ThinLTO RPM real ARMv7l pilot on RPi4 `.26`

**Date:** 2026-12-08. **Source experiment:** GitHub `a8d3ec57de883a3c048c5803041ac77b152918f5`. **Status:** bounded real-device pilot completed; formal performance attribution **INCONCLUSIVE** because of device environment instability. **Image-level QuickBuild:** **NO-GO** for all three RPMs on current evidence.

## Direct answer

All six private Baseline/Candidate loads and API workloads succeeded on the real ARMv7l board. No package produced a performance improvement large or stable enough to offset its measured RPM size growth. libwebp's Candidate median wall time was 0.23% lower, within the observed block variation, while its main RPM grew 20.90% and its combined private library mapping PSS rose 16 KiB. libpng was effectively unchanged in speed and grew in RPM/PSS. json-c was 1.26% slower by median wall time with unchanged mapping PSS. **Do not start a ThinLTO image QuickBuild from these three package results.**

## Identity and guard evidence

Only SDB serial `192.168.108.26:26101` was used. Preflight identified a Raspberry Pi 4 Model B Rev 1.5, ARMv7l, 4 KiB pages, kernel `6.12.80-arm-rpi4-v7l`, headed Tizen 11.0 Unified `tizen-unified-toolchain_20261203.094314_tizen-headed-armv7l`. Device glibc was `2.40-1.15.armv7l`; the paired RPM build root had `2.40-1.8.armv7l`. Device `/lib/ld-linux.so.3` SHA-256 was `d7039e125c02fc92c2432474ff50c9f5eb487be08bda8013035677b8803bfe63`; `/lib/libc.so.6` was `c81b7a9460550c3715e6ffdfd490b1afdb43fa7a4a12244fd1c9833c00d9fe97`. Live maps named `/usr/lib/ld-linux.so.3` and `/usr/lib/libc.so.6`; the relationship between these mapped paths and the separately hashed `/lib` paths was not checked by inode, so that exact path equivalence remains **UNKNOWN**. Successful loads establish compatibility for the exercised symbols only.

Installed package versions matched the source package versions: libwebp `1.4.0-1.1`, libpng `1.6.44-0`, libjson `0.18-0`, zlib `1.3.1-2.6`. The test did not install the experiment RPMs. It unpacked only private A/B library and benchmark bundles under `/opt/usr/home/owner/media/thinlto-rpm-pilot-a8d3ec5-20261208`. Uploaded `pilot_input.tar.gz` matched local SHA-256 `4f97db928406cf8db20ff449121e02e7226274778bf2600376eb1473834d08f6`; all six bundle `SHA256SUMS` passed on device. Bounded smoke and memory `maps` show each target DSO loaded from its own private Baseline/Candidate path, including libwebp's `libsharpyuv.so`. No system library was replaced.

The SDB identity was owner UID 5001 before and after. `/proc` access to each test process's own `smaps` worked without switching SDB to root. No system setting or security policy was changed.

## Method and environment limits

Order was libwebp, libpng, json-c. Each package had a one-iteration load/output smoke for both sides. Timing then used ten alternating ABBA/BAAB blocks: **20 independent fresh processes per variant**. Memory was sampled separately in **three fresh processes per variant**, after the workload while the process remained alive for three seconds. Each timing run recorded wall time, user/system CPU time, minor/major faults, temperature, current CPU frequency, and load. The same native benchmark executable and deterministic input were used for both sides; library choice came from private `LD_LIBRARY_PATH`. The workload performed five lossless WebP encode/decode iterations, ten PNG encode/decode iterations, or 50 parses of a fixed 5,000-object JSON document. All measured checksums matched within each pair. Throughput below is workload iterations per second, not whole-system throughput.

The governor remained `schedutil`. Both variants were pinned to CPU0 with process-local `taskset`; this did not change the system governor. Frequency snapshots were 1,500,000 kHz for all libwebp trials, 39/40 libpng trials and 39/40 json-c trials; one libpng Candidate snapshot was 1,400,000 kHz, one json-c Baseline snapshot 1,200,000 kHz. Overall timing-period temperature ranges were 43.8–47.7 °C (libwebp), 42.8–46.7 °C (libpng), and 43.8–47.7 °C (json-c). The preceding smokes probably warmed file caches, but page-cache state was **not independently verified**; none of these results is a cold-cache measurement. PMU cycles/instructions were unavailable to the owner environment (`perf` command absent); no configuration was changed to enable them.

**Environment instability:** two preflight `/proc/stat` intervals showed CPU2 almost fully busy, while visible process/thread counters did not identify the source; SMACK denied inspection of some other processes. Kernel logs also show repeated `eth0` Link Down/Up cycles roughly every 36 seconds during and after the pilot. No competing ThinLTO test process was visible, but absence of all other Session work cannot be proven. No further tests were started after the link instability was identified. These conditions limit precise timing attribution. The libwebp timing invocation emitted two shell startup diagnostics (`set: bad -e`, `sh: command: No such file or directory`); all 40 resulting records, checksum values and order were verified offline, but its early-exit shell guard cannot be claimed for that invocation. Subsequent package invocations used explicit `/bin/bash` and had no such diagnostics.

## Performance results

Each median is based on 20 raw trials. The range is the observed min–max, not a confidence interval. Positive wall/CPU delta means slower Candidate; positive throughput delta means faster Candidate. Full per-trial data and 10 paired block deltas are in [`metric-comparison.csv`](analysis/metric-comparison.csv), [`paired-blocks.csv`](analysis/paired-blocks.csv), and `raw/device-results/*-timing/timing.jsonl`.

| Package | Wall median A → B, ms | Candidate change | Observed A / B range, ms | Throughput A → B, iterations/s | CPU total median A → B, ms | Candidate faster blocks |
|---|---:|---:|---:|---:|---:|---:|
| libwebp | 2934.92 → 2928.11 | −0.23% | 2905.20–2975.30 / 2906.90–2967.12 | 1.704 → 1.708 | 2930.44 → 2924.81 | 7/10 |
| libpng | 2182.70 → 2184.68 | +0.09% | 2147.24–2213.16 / 2168.85–2217.24 | 4.581 → 4.577 | 2181.54 → 2184.00 | 4/10 |
| json-c | 1187.51 → 1202.45 | +1.26% | 1165.05–1247.13 / 1172.63–1230.23 | 42.105 → 41.582 | 1184.73 → 1201.97 | 4/10 |

Median minor faults A → B were 26,745 → 26,750 (libwebp), 1,293 → 1,296 (libpng), and 825 → 825 (json-c); every timing run had zero major faults. CPU user/system components and every trial remain in the raw JSONL and comparison CSV. The libwebp paired block mean deltas ranged −1.43% to +0.97%, broader than its −0.23% overall median observation. The data do not establish a repeatable, material ThinLTO speedup.

## Independent mapping memory results

Each value is the median of three readings per variant; within each pair all three readings for the listed library mapping metrics were identical. KiB below are actual `smaps`/`smaps_rollup` readings for the test process, not static ELF estimates. A/B processes were not concurrent, so their PSS values are compared rather than summed across trials.

| Package / mapping | Library PSS A → B | Code mapping RSS A → B | Code mapping PSS A → B | Library Private Dirty A → B | Whole-process PSS A → B |
|---|---:|---:|---:|---:|---:|
| libwebp main DSO | 192 → 204 | 156 → 164 | 154 → 162 | 8 → 12 | 544 → 561 |
| libwebp + libsharpyuv | 208 → 224 | 164 → 172 | 162 → 170 | 16 → 24 | same process as above |
| libpng | 128 → 132 | 92 → 96 | 90 → 94 | 12 → 8 | 408 → 412 |
| json-c | 48 → 48 | 24 → 24 | 24 → 24 | 8 → 8 | 3074 → 3074 |

All 18 memory processes reported zero SwapPss. Shared Clean and RSS details, all six raw `smaps`/`maps`/`smaps_rollup` sets per package, and process identity are preserved in `raw/device-results/*-memory/` and the comparison CSV. The libwebp package aggregation adds its two distinct DSO mappings once each; it does not double-count shared pages across processes. No system PSS benefit is claimed.

## Size, function, compatibility and decision

Static RPM/ELF data are reused unchanged from [`../REPORT.md`](../REPORT.md): main RPM size changed +20.90% for libwebp, +16.92% for libpng, and +6.29% for json-c; main `.text` changed +17.00%, +6.21%, and −0.22%, respectively. The runtime memory observations are directionally consistent with the larger libwebp/libpng code mappings. RPM compression and ELF size remain different measures from resident memory.

| Package | API/output | Loader/private mapping | ABI/EHABI scope | Decision for image QuickBuild |
|---|---|---|---|---|
| libwebp | PASS: lossless encode/decode and pixel checksum | PASS | Static ABI/security checks from package study; real C++ unwind and full consumer suite **NOT_TESTED** | **NO-GO**: negligible timing change, +16 KiB package mapping PSS, +20.90% main RPM |
| libpng | PASS: encode/decode and pixel checksum | PASS | Same limitation | **NO-GO**: no timing gain, +4 KiB library PSS, +16.92% main RPM |
| json-c | PASS: 5,000-object parse and field checksum | PASS | Same limitation | **NO-GO**: observed median slowdown, unchanged PSS, +6.29% main RPM |

No bounded benchmark process crashed or returned an error. The checked kernel log contained no matching benchmark segfault or OOM entry, but that is not a complete device functional/security certification. Actual application consumers, malformed-input handling, EHABI C++ exception paths, and long-run stability are **NOT_TESTED**. Because of CPU2 accounting and periodic Ethernet flaps, formal No-Regression remains **INCONCLUSIVE**. These three RPMs do not currently justify ThinLTO image-level QuickBuild; a future owner-provided workload would need to show a material, reproducible benefit on a stable device before reconsideration. The platform adaptation work remains valid as an opt-in capability, separate from this product decision.

## Cleanup and evidence

The private directory was removed only after all raw timing, memory and smoke files were pulled. Cleanup required the exact uploaded archive hash; the follow-up check found `PRIVATE_REMOVED`, owner UID 5001 and no named benchmark/run-script process. SDB root was never enabled, so no permission-state restoration was needed. No other device was accessed, and no system RPM, loader, libc, governor, cache or security policy was modified.

Evidence index: [`pilot-summary.json`](analysis/pilot-summary.json), [`metric-comparison.csv`](analysis/metric-comparison.csv), [`paired-blocks.csv`](analysis/paired-blocks.csv), [`raw/preflight/device-identity.txt`](raw/preflight/device-identity.txt), [`raw/device-kernel-events.txt`](raw/device-kernel-events.txt), [`raw/cleanup-verification.txt`](raw/cleanup-verification.txt), and the raw per-trial directories. Exact commands and exit status are saved beside each SDB output. [`SHA256SUMS`](SHA256SUMS) hashes the retained evidence.
