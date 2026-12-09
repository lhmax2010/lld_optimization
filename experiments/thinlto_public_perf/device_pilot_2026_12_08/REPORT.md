# ThinLTO HarfBuzz / RE2 / FFmpeg ARM device pilot — admission result

**Date:** 2026-12-08. **Target:** only `192.168.108.26:26101`. **Overall:** **BLOCKED at device admission**. No benchmark, functional smoke, private payload upload, RPM install, memory sampling, or device-side file creation occurred in this round. There are **zero** real ARM A/B samples for all three components; performance and runtime memory changes are UNKNOWN. Previous QEMU function results are not device performance evidence.

## Admission evidence

The explicit owner SDB read confirmed UID 5001, ARMv7l, Tizen 11 headed snapshot `20261203.094314`, kernel `6.12.80-arm-rpi4-v7l`. `/lib/ld-linux.so.3` SHA-256 is `d7039e125c02fc92c2432474ff50c9f5eb487be08bda8013035677b8803bfe63`; `/lib/libc.so.6` is `c81b7a9460550c3715e6ffdfd490b1afdb43fa7a4a12244fd1c9833c00d9fe97`. These match the prior `.26` pilot's hashed `/lib` files. The mapped `/usr/lib` loader/libc inode relationship and actual private test mappings were not rechecked; they remain **UNKNOWN** because no payload was run. No device package dependency or HarfBuzz `GCC_3.5` compatibility test was performed.

The prior CPU3 anomaly did not recur in this short interval: CPU3 was 3.57% then 2.78% busy; CPU2 was 4.55% then 2.40%. A new interfering load was present: CPU1 was **100.00% then 96.42% busy** over two consecutive five-second `/proc/stat` intervals. A later instantaneous `top` read showed CPU2 at 100%, indicating that the hot work was not confined to the earlier core. Owner-visible `ps` did not identify a reliable process owner, and no process was stopped. Temperature readings were 38.946–39.920 °C. CPU frequency was not captured, so frequency stability is **UNKNOWN**.

SDB connected, disappeared before the next explicit command twice, failed one immediate reconnect, then allowed read-only samples. A three-packet ping had no loss, while `eth0/carrier_changes` stayed at 23 during ten seconds; neither short observation clears the prior longer-period network concern. The fluctuating SDB session and near-saturated core fail the predeclared stable, interference-free timing gate. [Full command transcript and kernel counters](raw/device_preflight_transcript.md); [derived CPU intervals](raw/cpu_intervals.csv). No more device commands were issued after the bounded checks. The attempted host-side SDB disconnect reported the `.26` session had already disappeared. SDB remained owner, and there is no test process or test file to clean.

## Reused input identity and existing static evidence

Local artifact hashes are in [artifact_hashes.sha256](artifact_hashes.sha256). They identify the existing host payloads, **not** any file loaded on this device. HarfBuzz/FFmpeg source pair, ABBA/BAAB runner and fixed font/WAV are described in the existing [`RUNBOOK.md`](../bench/RUNBOOK.md). The RE2 pair has fixed `FullMatch` smoke source and built RPM/DSO, but this checked `task_b/bench` contains **no ready ARM performance benchmark executable** for compilation, matching or complex inputs. Its native performance workload must be fixed and audited before a resumed RE2 timing run; this round did not build one.

| Existing local paired result | HarfBuzz | RE2 | FFmpeg |
|---|---:|---:|---:|
| Main RPM change | −7.78% | −4.00% | +5.61% |
| ELF change | −11.33% (8 ELFs total) | −5.44% (`libre2.so.11`) | +5.06% (7 ELFs total) |
| `.text` change | −10.30% | −4.28% | +0.42% |
| PT_LOAD file bytes change | −8.09% | −4.09% | −0.33% |
| This round's real ARM timing samples per side | 0 | 0 | 0 |
| This round's independent memory samples per side | 0 | 0 | 0 |

These size values are **previous local build measurements**, not this device's PSS or throughput. HarfBuzz and FFmpeg came from one older local GBS root; only 35/151 and 14/115 listed build-root NEVR respectively matched the official snapshot. RE2 matched 14/117 and used a locally older Clang RPM. The pairs support local single-variable comparison but **not** strict official Toolchain snapshot attribution. Prior static ABI checks found a new `libgcc_s.so.1` / `GCC_3.5` requirement in Candidate `libharfbuzz-subset.so`; its device loader/function compatibility remains **NOT_TESTED**. FFmpeg's private AAC function and HarfBuzz shaping/subset QEMU smokes were already recorded in the source reports; they were not rerun or promoted to device PASS. RE2 QEMU `FullMatch` likewise remains function-only evidence.

## Per-component result and decision

| Component | Device performance / memory | Device function / loader / EHABI | Decision |
|---|---|---|---|
| HarfBuzz | BLOCKED; latency, throughput, CPU time, PSS, code residency and Private Dirty UNKNOWN | NOT_TESTED; especially `libgcc_s` and `GCC_3.5` | **Conditional Go** to a resumed isolated pilot after stable admission and loader/dependency smoke. Image QuickBuild remains blocked by official root drift and runtime evidence. |
| RE2 | BLOCKED; all device metrics UNKNOWN | NOT_TESTED; Abseil and actual mapping identity UNKNOWN | **Conditional Go** to a resumed pilot after stable admission and a fixed ARM benchmark executable. Image QuickBuild remains blocked by official root drift and runtime evidence. |
| FFmpeg | BLOCKED; AAC/decode device metrics UNKNOWN | NOT_TESTED | **No-Go for image promotion now** because main RPM grows 5.61% and no real ARM speed benefit has been measured. A bounded device pilot remains justified only after stable admission. |

No component gets a performance, memory, full ABI, EHABI semantics, or product security PASS from this round. The `readelf --unwind` static format checks in prior reports do not establish exception-path correctness.

## Resumption gate

Use only `.26` in a confirmed idle window. Repeat a bounded CPU2/CPU3 and all-core `/proc/stat` admission long enough to observe stable load, plus SDB/carrier stability; do not change governor, cache, system settings or other processes. Verify exact private DSO/RPM hashes and loader/dependency mapping before any smoke. Stop on loader/function mismatch. Then run the existing HarfBuzz and FFmpeg fixed workloads as short ABBA/BAAB pilots, with memory measured separately. RE2 needs a ready, fixed native ARM benchmark before timing. Even if those pass, restore the official matching dependency closure and repeat package A/B identity checks before any ThinLTO image-level QuickBuild proposal.
