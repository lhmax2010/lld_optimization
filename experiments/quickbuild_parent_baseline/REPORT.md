# P0 matched parent Baseline: execution checkpoint

**Status as checked 2026-12-02 18:50 PST: parent Base QuickBuild 1247057 RUNNING. No Unified image Baseline exists yet. Image A/B attribution and true-device results remain NOT_TESTED.**

## What has been launched

One Base Toolchain QuickBuild was submitted through the authorized QuickBuild UI: [1247057](https://quickbuild.tizen.org/build/1247057). The published overview was read back and confirms:

| Input | Value |
|---|---|
| Configuration | `root/CI_TIZEN/TIZEN/Tizen/Tizen-Base-Toolchain/RBS/TRIGGER` (ID 1917) |
| Build mode | Full; repository type ALL |
| Build reference/Profile | Snapshot Number; `tizen-base-toolchain_20261127.122133` |
| Base input | `tizen-base-toolchain_20261030.061318` |
| Modified package list | `platform/upstream/llvm@2c661e1c3976c8108987e05049af5cafd665a18d` |
| Target children | `standard-armv7l:aarch64:x86_64`, matching candidate Base runs |
| Project branch | `tizen_base` |
| QB output snapshot name while running | `tizen-base-toolchain_20261203.022926` (publication must still be verified) |

`base-request.json` and `base-build-status.json` contain the exact request and last observed state. No new LLVM patch or Gerrit change was created. The local Gerrit tracking ref for `sandbox/liushanshan/lld` points to this parent; a live SSH ref query was denied by the available public key, so current remote-branch reachability is **UNKNOWN** until the QuickBuild source-fetch step succeeds.

## Why one parent Base may serve both experiments

The ICF Base QB 1245787 and RELR Base QB 1244549 were run in the **same QuickBuild configuration**, both Full, with the same Profile snapshot `20261127.122133`, the same Base input `20261030.061318`, the same architecture children and a package list differing only in LLVM VCS. Their published Base source manifests have 251 projects and differ only at `platform/upstream/llvm`. Their LLVM ARM build logs show the same 131 resolved dependency slots, including `clang-accel-x86_64-armv7l-0.4-2.2`, and identical CFLAGS, CXXFLAGS and LDFLAGS lines after removing timestamps. `base-candidate-inputs.json` and the frozen logs record this comparison.

The resulting Base binary repositories are **not byte-identical**: 746 of 1,704 RPM entries have different archive checksums, 5 have different NEVRs (x86_64 `bash`, `jsoncpp`, `jsoncpp-devel`, `grep`, plus noarch `grep-locale`), and 48 VCS fields differ across the 16 LLVM-family package names and three architectures. The `clang-accel-x86_64-armv7l` output keeps release `0.4-2.3` but has a different RPM hash. Those are *output* differences, not by themselves proof of different source inputs; they may include LLVM effects, downstream rebuilding and build metadata. The 5 NEVR differences still require post-build assessment for image comparability. Do not assert a strictly controlled image A/B until the new Base package identities, build macros and actual Unified outputs have been audited.

The ICF Unified QB 1246356 and RELR Unified QB 1245047 use the same Profile snapshot `20261127.023012`, Full build mode and **identical** 3,578-character modified-package list (SHA-256 `4be51275ada33979ae008fcb77377460433bdf0b110429c38b47260a923b093c`). Their 1,028-project Unified source manifests are identical, and their image recipe is equivalent after snapshot IDs, dates and generated UUIDs are normalized. Their Base URLs point to their respective candidate Base snapshots. A single parent Base and one Unified headed ARMv7l build using this same list/profile is the minimum controlled-input plan. The exact number of *strictly comparable* ELF/RPM pairs can only be determined after the parent outputs exist; if independent Base/toolchain/package-version drift remains, the affected candidate jobs must be rebuilt from a frozen common dependency set or excluded from causal totals.

## Safe ICF warning result

See [WARNING_ANALYSIS.md](WARNING_ANALYSIS.md). All 31 new address-significance warnings have been assigned to `linux-rpi` (30) or `nsjail` (1). The `nsjail` link argv is identical to the prior Baseline, and the malformed `libkafel.o` was produced by the logged `ld -r` + `objcopy` sequence. Published debug symbols and verified debug links show no newly aliased functions in the sampled 64 kafel/policy-related names. `perf` is byte-identical between existing Baseline and ICF; `bpftool` `.text` is 680 B smaller with five observed symbol alias groups, none involving sampled `libbpf.c`/`libbpf_probes.c` local functions. Static ABI/hardening checks of these outputs found no new signature or security-flag difference. The warning denotes conservative ICF treatment; security functionality has **not** been run.

## Required continuation after 1247057 succeeds

1. Run `python3 experiments/quickbuild_parent_baseline/check_base_status.py`. It checks the published Base manifest's LLVM VCS and inherited Base ID, then writes `base-build-status.json`. Confirm the ARM LLVM RPM identity and compare the 131 LLVM build dependencies, accelerator release/hash, effective macros and Base source manifest against both candidates. Stop on a mismatch.
2. Submit **one** Unified Toolchain QuickBuild using the published parent Base URL, Full/ALL, **Ref. Snapshot** Profile `tizen-unified-toolchain_20261127.023012`, `PROJECT_BRANCH=tizen`, the exact `unified-modified-list.txt` content and the same child configurations and target images as 1246356/1245047. Record the form before submission and read back the actual build overview. Do not submit a duplicate.
3. When the Unified headed ARMv7l image succeeds, verify official checksum and manifests, download only that **new** archive, and run the frozen Phase 4A/P0 inventory and A/B scripts against the new parent Baseline. Compare both candidates by source/path/RPM, report matched-cohort and unmatched totals separately, and check RELR target conservation, ICF symbol folding, ABI/security flags and warnings. Preserve full raw data and hashes. Do not attribute all archive or PSS differences to LLD without passing the input comparison.
4. Prepare the device legs using the existing [P0 device plan](../quickbuild_image_validation/p0/device-validation-plan.md). Flashing is **not authorized** in this task; no device was connected. During any separately authorized parent Baseline device leg, capture at least three stable idle G0 `/proc` snapshots and aggregate System PSS, Private Dirty, Shared Clean, code RSS, SwapPss, MemAvailable and mapping-process counts before the candidate legs.

## Current validation status

| Gate | Status |
|---|---|
| Parent Base request identity | PASS — exact UI submission and overview readback |
| Parent Base build | IN_PROGRESS — QB 1247057 |
| Parent Base output source/dependencies | BLOCKED until publication |
| Matching Unified Baseline image | NOT_TESTED |
| Attributable ICF/RELR image size and coverage | NOT_TESTED |
| ICF warning static root-cause assessment | PASS for listed inputs/outputs; runtime security UNKNOWN |
| Device memory/performance and G0 | NOT_TESTED; no image deployment |

The pre-existing images and Phase 4A/P0 results were reused; no old evidence, GBS configuration, production image or device setting was modified.

`watch_parent_base.py` is running as a bounded **read-only** watcher: it checks QuickBuild every five minutes for at most 12 hours, writes `watch-history.jsonl`, and stops on a terminal state. It never triggers a second build. The dedicated Chrome profile used to submit 1247057 was closed and its transient profile data removed after the form and overview were verified.
