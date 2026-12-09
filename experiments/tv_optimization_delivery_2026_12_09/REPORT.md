# LLVM/LLD TV-directed optimization on the RPi4 development platform

**Research positioning corrected on 2026-12-09.** Target product: TV Tizen. Current LLVM/LLD adaptation, package and image optimization Baseline: **Tizen headed ARMv7l RPi4**. The TV product has not yet completed LLD adaptation; its private source versions, Kernel config and toolchain are **future integration inputs**, not current RPi4 research blockers. No new device connection, flash or QuickBuild was made in this correction.

## Matched development inputs

RPi4 Baseline QuickBuild 1247737 uses Unified `20261203.094314`, Base `20261203.022926` and a previously verified archive SHA-256 `3a47ea9c7ea05c3f9756ecd265694996a04cc52e23e269c1f0ff93f46c536207`. The saved source manifest and RPM pairs establish Dali3 adaptor 3.0.0-1, GStreamer 1.24.11-42, Chromium 1.1.144-1, CoreCLR 10.0.10-0 and linux-rpi Kernel source revision `42aeefac...`; the RPi4 running release was 6.12.80-arm-rpi4-v7l. [RPi4 admission](../../build_guides/tv_optimization/rpi4_admission/README.md) and [input status](TV_INPUT_STATUS.md) separate verified inputs from missing build recipes. The matching [Dec 3 Kernel development/boot RPMs](../rpi4_kernel_input_admission/REPORT.md) now provide an independently verified `.config`, `zImage` and module symbol identity; the older SDK was not silently substituted.

The bounded TV board check confirmed that Chromium, CoreCLR, GStreamer and **Dali2** are installed and TV Kernel release is 6.12.60. It was degraded and heavily loaded, so TV workload/PSS/performance were not measured. Detailed product identity and internal VCS stay local; [target table](TV_TARGET_CANDIDATES.md) maps those product families to public RPi4 counterparts without claiming version equality.

## Existing measured results retained at their original scope

- **Guarded RELR:** RPi4 experimental image pair enabled RELR in 1,329 additional ELF; paired ELF bytes −6,783,840 B and dynamic relocation bytes −6,918,456 B. Download archive **+117,941 B**, with Base input drift; this is not a strict compressed-image single-variable gain. Prior geocoding local RPi4 mapped-library PSS fell 4,576→1,600 KiB, but is not system or TV PSS.
- **Safe ICF:** older RPi4 image `.text` aggregate −2,613,884 B, before the independent ARM EHABI correctness fix; download archive **+459,867 B**. Corrected policy's current-image size/runtime effect remains UNKNOWN. Do not repeat ordinary package experiments merely to count results.
- **ThinLTO:** GStreamer 1.24.11 official-root single-variable pair used 409/409 identical build-dependency NEVR. Across 157 paired ELF: −107,556 B; main RPM **+3,304 B**; one weak export changed. Actual backend passed, strict ABI did not. Existing HarfBuzz/RE2/FFmpeg and prior RPM evidence remain valid within their own build/device scopes. ThinLTO default-off platform adaptation remains mandatory, with owner review pending.
- **Formal LLD patches:** the `tizen_base` Guarded RELR local port passed 2,557 standard LLD tests; independent ARM EHABI ICF correctness fix passed 2,559. Neither is formally merged or product enabled. See [delivery matrix](../comprehensive_delivery_batch_01/DELIVERY_MATRIX.md).

The [15-technique matrix](TECH_MATRIX_15.md) and [source capability notes](SOURCE_CAPABILITY_TV.md) distinguish compiler capability, controlled component A/B, RPi4 image evidence and future TV acceptance. No TV product optimization benefit is reported.

## Build handoff and next actual work

[RPi4 build Guides](../../build_guides/tv_optimization/README.md) now prioritize Dali adaptor and the actual RPi4 Kernel, then GStreamer, Chromium and CoreCLR. They use one frozen Baseline and independent named Candidates, recording source/config/dependency/toolchain hashes, full argv, wall time, peak RSS and ELF/RPM/Kernel image bytes. The existing GStreamer A/B is reused. New Dali/Kernel/Chromium/CoreCLR Candidate builds have **not** run; their missing package-specific inputs are listed in `TV_INPUT_STATUS.md`. Guide syntax and synthetic host tests are not product or RPi4 package-build results.

The exact [Dali3 adaptor SRPM and spec](../rpi4_dali_source_admission/REPORT.md) have now been checksum-verified against the Unified snapshot; its Baseline already uses `-Os`, function/data sections and GC. The remaining Dali admission work is the matched GBS dependency lock, final link command, actual toolchain hashes and controlled Baseline artifact. For the Kernel, the Dec 3 config/boot identities are now verified; actual build argv and binary toolchain identity remain. Large builds can run on an authorized high-performance machine after those inputs are pinned. Future TV LLD adaptation is an independent phase with its own ABI, loader, Kernel, business, security and runtime gates.
