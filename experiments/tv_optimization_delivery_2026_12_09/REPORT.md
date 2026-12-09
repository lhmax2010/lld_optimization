# TV Platform + Kernel LLVM/LLD optimization handoff — 2026-12-09

**Status: TV product family/installed components are confirmed by a bounded read-only board check; matched source/build identity and product optimization A/B remain BLOCKED.** This public report omits the private product build ID, internal VCS locations, detailed device identity and product files. It does not present a headed RPi4 image as a TV product or a Guide as a completed build. No new device access, QuickBuild or large package/kernel compilation was performed in this revision.

## 1. Evidence boundary and candidate choice

The **historical experimental image** is Tizen headed ARMv7l QuickBuild **1247737**, Unified snapshot `20261203.094314`, Baseline archive SHA-256 `3a47ea9c7ea05c3f9756ecd265694996a04cc52e23e269c1f0ff93f46c536207`. Its rootfs contains 1,250 installed package entries and 2,838 ELF paths. The earlier G0 memory sample is from a different boot/image; only exact-hash matches can be attached to a 1247737 ELF, and even those are **not** candidate runtime effects. A bounded read-only TV check now confirms Tizen 10 TV, ARMv7l/4 KiB, Kernel 6.12.60 and installation of Chromium, CoreCLR, GStreamer and Dali2. The device was degraded and heavily loaded, so **runtime hotspot, performance and memory measurements were not admitted**. Actual TV product source/config/toolchain and full image manifest are still unavailable here.

The **five main TV work objects** are Dali2 UI, Kernel 6.12.60, GStreamer media, Chromium/Web and CoreCLR/JIT. Installation is confirmed; active TV workload exposure and matched A/B are **UNKNOWN**. [Target shortlist](TV_TARGET_CANDIDATES.md) distinguishes actual TV installation from old headed-image statistics. Dali3, LWE, Bluetooth and EFL are excluded as representative TV objects. The old GStreamer ThinLTO A/B is reused only as historical component evidence.

The [sanitized input-status matrix](TV_INPUT_STATUS.md) records which TV source/config/toolchain facts remain missing; private RPM VCS tags and exact versions are retained locally only.

`derive_tv_focus.py` projects ten explicit platform ELF paths from the **existing** 1247737/RELR/ICF paired CSVs and G0 exposure projection. It writes [paired numbers](tv-focus-elf-pairs.csv) and [input SHA/selection provenance](input-provenance.json); it does not scan or download an image. Important direct observations:

| Existing headed-image ELF | RELR ELF delta | Safe ICF `.text` delta | G0 mapping evidence | Limit |
|---|---:|---:|---|---|
| Chromium impl / V8 | 0 / 0 B | 0 / 0 B | Exact hash; 21,840 / 6,892 KiB PSS | Large coverage gap; neither candidate changed these files. TV workload UNKNOWN. |
| CoreCLR / CLR JIT | −158,784 / −18,508 B | −73,544 / −40,328 B | Exact hash; 2,546 / 1,345 KiB PSS, 3 processes each | Static byte reductions are not measured PSS. ICF figures precede EHABI correctness fix. |
| GStreamer core / gstbase | −14,716 / −124 B | 0 / 0 B `.text` | Existing `gst-launch-1.0`; prior G0 core 520 KiB/2 PIDs, hash UNKNOWN | TV media pipeline and mapped file identity unconfirmed. |
| Dali3 adaptor | −31,344 B | −65,756 B | Prior G0 1,189 KiB/4 PIDs, **hash mismatch** | Historical headed-only result; the TV product uses Dali2, so this row cannot estimate Dali2. |

Across the **headed experimental image**, Guarded RELR enabled 1,329 new RELR ELF and paired ELF bytes fell 6,783,840 B; dynamic relocation sections fell 6,918,456 B. The tar.gz download archive grew 117,941 B and Base RPM archive hashes drifted, so this is not a strict single-variable compressed-image result. Safe ICF `.text` sum fell 2,613,884 B in the old policy image, before the EHABI fix. Its download archive grew 459,867 B. Neither observation is a TV product saving. Earlier RPi4 geocoding mapping PSS fell 4,576→1,600 KiB (−65.03%); it is a local historical result, not an all-system or TV effect.

## 2. Fifteen technique conclusions, no result inflation

[Technique matrix](TECH_MATRIX_15.md) provides a separate status and next gate for all 15 requested directions; [bounded LLVM source notes](SOURCE_CAPABILITY_TV.md) verify the native hooks and applicability limits for ThinLTO, Outliner, GFM, WPD, Oz and ARM hardware divide. Three mature tracks carry real experimental evidence: Guarded RELR image static plus limited device observation; old-policy Safe ICF image static plus limited device observation; and multiple component ThinLTO A/B, including the official-root GStreamer pair (157 ELF −107,556 B; main RPM **+3,304 B**; weak `libgstcuda` export difference). ThinLTO platform adaptation is mandatory and its **default-off** configuration is locally prepared for review, while product enablement requires QB worker macros, opt-outs, archives, ABI and real TV workload gates. None of the 15 has TV product E5 acceptance. Kernel ThinLTO, kernel DCE and kernel CodeGen have **no actual TV kernel input or A/B result**. Historical LWE/Bluetooth/EFL experiments are mechanism history only and are not used as TV representatives.

## 3. Internal high-machine build tasks delivered now

[Build guides](../../build_guides/tv_optimization/README.md) now prioritize Dali2 and Kernel 6.12.60, followed by GStreamer, Chromium and CoreCLR. Each has a private local-contract example, prepare/baseline/candidate/analyze/collect scripts and result template. The shared runner uses one frozen Baseline and independent Candidate checkouts, rejects undeclared argv changes, binds the exact product package entry plus build config/spec hashes to source/toolchain/dependency identity, records wall time and peak process resource logs, supports CPU jobs and optional transient user-scope memory bounds, and retains failures/full artifacts locally. Kernel compressed boot outputs are compared as binary bytes, not parsed as ELF. Selected-evidence export requires explicit owner approval and has **no network upload**. Updated syntax and missing-contract checks passed for all five tasks; a tiny synthetic host-GCC flow and three negative admission checks also passed. These are **not** TV builds.

All five actual internal-machine builds are **UNVALIDATED**. The TV board proves installation, not source/config/flags or active hotspots. Dali2 and Kernel are first priority; both are **BLOCKED** until the owner supplies the actual source/config/dependencies/argv, and Kernel also needs boot/module identities. GStreamer, Chromium and CoreCLR require the same TV-matched source and recipe admission. No product source or product file is copied into GitHub.

## 4. Formal change and product status

- The [Guarded RELR formal-branch review package](../comprehensive_delivery_batch_01/task_a_relr/REPORT.md) is on current fetched `tizen_base` `d690b3a...`: independent LLD build PASS, focused lit 1/1, standard `check-lld` 2,557 passed / 624 unsupported / 0 failed. It is **not merged** or product-default enabled.
- The [ARM EHABI ICF correctness patch](../comprehensive_delivery_batch_01/task_b_ehabi/REPORT.md) is independent of the Safe ICF default policy. Focused ARM/All/Safe/PREL31/non-ARM tests passed **6/6**; the complete standard suite passed **2,559**, with 624 unsupported and 0 failed. Corrected old LWE 1.5.11 relink retained −420,064 B ELF and −81,152 B `.text` versus ICF-none; it is not a current TV/image benefit.
- The [ThinLTO default-off Base configuration](../comprehensive_delivery_batch_01/task_c_thinlto/REPORT.md) applies cleanly to current `scm/meta/qb` master, with 16/16 prior macro expansion checks. Unified experimental enable is a separate draft, not activated; GStreamer weak-export ABI and HarfBuzz added `libgcc_s` dependency remain review items.

No Gerrit, upstream, QB or product integration was performed by this handoff. The full [delivery matrix](../comprehensive_delivery_batch_01/DELIVERY_MATRIX.md) distinguishes local packages from merged/approved changes.

## 5. Minimum external inputs to turn this into actual TV evidence

1. From the internal build host, owner-approved TV image checksum and installed-package manifest, plus exact selected package-line hashes. Installation is confirmed on the board, but full immutable image/package input is needed for a reproducible build.
2. Actual TV Kernel source mirror commit mapped to the private source-revision tag, frozen `.config` SHA-256, module/boot image list, current Clang/LLD argv and product KMI/security requirements.
3. Dali2 and other TV package source/recipe revisions, matching dependency locks, Clang/LLD binary hashes, final build commands and owner-approved TV workload/ABI/functional oracles.

Until those inputs arrive, **TV_COMPONENT_AB=BLOCKED, TV_KERNEL_AB=BLOCKED, TV_PRODUCT_BENEFIT=UNKNOWN**. No historic mechanism result is promoted to a product claim. The independent EHABI regression is closed locally; external LLD/QB review and owner-populated internal build contracts are next. Device performance/memory work also waits for an approved stable test window. The Guide can be pulled immediately for environment filling and syntax review.
