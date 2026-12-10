# D6: GStreamer native runtime helpers through existing libgcc_s

**Status: FAIL for the stipulated ABI gate; package build BLOCKED at build admission.** The saved native GStreamer 1.24.11 linker inputs support a reproducible, single-option re-link and show a real static size decrease. However, 108/157 outputs lose the non-helper `raise@GLIBC_2.4` dynamic import. The task explicitly required non-helper imports to remain unchanged, so the candidate cannot be promoted. Runtime correctness and performance remain NOT_TESTED.

## Method and identity

The existing 409-dependency GBS native root, original `baseline-execve.log`, 157 target list and original LLD were reused. The [relink script](../r2_2026_12_10/relink_shared_helpers.py) replays each complete original argv as R0. Every R0 ELF matched its saved original SHA-256 (**157/157**). R1 inserts exactly `--push-state --as-needed -lgcc_s --pop-state` immediately before the first driver-appended `-lgcc`. All inputs, linker executable, other flags and link order remain the same. `--why-extract` is used for evidence on both arms. Serial re-links wrote only local scratch outputs; no RPM, device or image was changed. The [set runner](../r2_2026_12_10/run_shared_helper_set.py) and [per-ELF summary](relink-157.csv) retain reproducible commands, deltas and output hashes. Full original argv/outputs remain local.

| Metric across 157 unstripped ELF | Native R0 | Shared-helper R1 | R1−R0 |
|---|---:|---:|---:|
| ELF bytes | 61,239,604 | 60,582,564 | **−657,040 (−1.073%)** |
| `.text` bytes | 8,248,288 | 8,110,704 | **−137,584 (−1.668%)** |
| PT_LOAD file bytes | 13,639,036 | 13,517,208 | **−121,828 (−0.893%)** |
| `.plt` bytes | 453,504 | 457,440 | +3,936 |
| `.got` bytes | 8,716 | 8,716 | 0 |
| `.rel.plt` bytes | 224,240 | 226,208 | +1,968 |
| `.dynsym` bytes | 581,280 | 585,216 | +3,936 |
| `.dynstr` bytes | 895,057 | 899,667 | +4,610 |
| `.gnu.version_r` bytes | 17,632 | 17,632 | 0 |
| Dynamic libgcc helper imports | 278 | 632 | +354 |
| Extracted libgcc.a members | 527 | 0 | −527 |

111/157 individual ELF shrank by file bytes. All 157 already required `libgcc_s.so.1`; **zero new DT_NEEDED** entries were introduced. SONAME, exported dynamic symbols, parsed security properties and unwind parse status matched for all 157. But 108 ELF lost `raise@GLIBC_2.4` from the non-helper import set, because the native libgcc members that referenced it were no longer extracted. No other non-helper import was added or removed. This is a real ABI/dependency-surface change even if it might be benign in a particular loader environment. The new helper imports carry `GCC_3.0`/`GCC_3.5` requirements; exact versions must be reviewed against target `libgcc_s` and consumers. The unchanged `.gnu.version_r` byte count does not prove version needs are unchanged.

The D4 Baseline rootfs census found up to **735,400 bytes** of selected static helper code patterns across 594 ELF. That is a different image-wide static upper bound, **not additive** to these 157 unstripped-link deltas. D6 does not measure stripped RPM bytes, image bytes, PSS, startup cost, or PLT-call performance. The apparent ELF shrink does not override the failed non-helper import gate.

## Decision and next gate

**NO-GO for package-level adoption of this exact option sequence now.** A future candidate may establish an explicit, reviewed contract for the removed `raise` import and target `GCC_*` version requirements, then repeat the exact-input ABI gate before spending resources on a GBS package build. Such a follow-up is a new experiment; it must not be represented as part of this single-variable A/B. The local raw CSV SHA-256 is `96fd9cd68c304b557e7d39d862ca27d8386556c48555f1d69949098b91844b9c`; the sanitized public CSV SHA-256 is `4434acf18ee67b79a13b8de3dfd54fd7f21fd85df814d5eab78240f169ca7470`.

## R2 addendum: conditional GBS package stage

The task-file condition for considering package A/B is a net shrink in exact-input re-links; this condition was met. The package stage was therefore checked separately. The established GStreamer GBS recipe uses a privileged `isolate-root.py` entry to create the private user/mount/PID build environment. At this follow-up, available memory was **11,769,512 KiB** (above the 10 GiB task gate), and the working volume reported **39 GiB** free. The process UID was 1000 and noninteractive `sudo -n -v` returned exit 1. No normal administrator authentication was available for an unattended build. The existing isolation method was not bypassed, and no new build root, source candidate or RPM was created. **Package build: BLOCKED_AUTH; RPM size, actual package linker argv and package ABI: NOT_TESTED.**

This admission block does not change the re-link ABI result: 108 non-helper imports differ. Even if the package build later succeeds under the normal authorized GBS entry, the resulting RPM must remain a research artifact until that ABI difference and `GCC_*` version requirements are reviewed. No formal patch review or submission is proposed in this phase.
