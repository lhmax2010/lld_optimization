# TV Platform + Kernel LLVM/LLD optimization handoff — 2026-12-09

**Status: TV product attribution and actual kernel build are BLOCKED on product inputs.** This report extracts existing optimization evidence, prepares fail-closed high-machine build tasks and identifies the smallest required TV inputs. It does not present a headed RPi4 image as a released TV product or a Guide as a completed build. No device, QuickBuild or large new package/kernel compilation was started for this TV task.

## 1. Evidence boundary and candidate choice

The verified image is Tizen headed ARMv7l QuickBuild **1247737**, Unified snapshot `20261203.094314`, Baseline archive SHA-256 `3a47ea9c7ea05c3f9756ecd265694996a04cc52e23e269c1f0ff93f46c536207`. Its published rootfs contains 1,250 installed package entries and 2,838 ELF paths. The earlier G0 memory sample is from a different boot/image; only exact-hash matches can be attached to a 1247737 ELF, and even those are **not** candidate runtime effects. The user's actual TV product image, source manifest and kernel identity have not been provided or found in the bounded workspace evidence.

The provisional **four Platform/Kernel work objects** are Chromium/Web runtime, CoreCLR/CLR JIT, GStreamer media, and the actual TV Kernel. Dali adaptor is a fifth **conditional** UI target only if the TV product uses the same stack; its G0 hash differs from the new Baseline. [Target shortlist](TV_TARGET_CANDIDATES.md) gives source VCS, installed/mapped evidence, benchmark entry and gate. LWE, Bluetooth and EFL are excluded as representative objects. GStreamer ThinLTO A/B is already complete and is not repeated.

`derive_tv_focus.py` projects ten explicit platform ELF paths from the **existing** 1247737/RELR/ICF paired CSVs and G0 exposure projection. It writes [paired numbers](tv-focus-elf-pairs.csv) and [input SHA/selection provenance](input-provenance.json); it does not scan or download an image. Important direct observations:

| Existing headed-image ELF | RELR ELF delta | Safe ICF `.text` delta | G0 mapping evidence | Limit |
|---|---:|---:|---|---|
| Chromium impl / V8 | 0 / 0 B | 0 / 0 B | Exact hash; 21,840 / 6,892 KiB PSS | Large coverage gap; neither candidate changed these files. TV workload UNKNOWN. |
| CoreCLR / CLR JIT | −158,784 / −18,508 B | −73,544 / −40,328 B | Exact hash; 2,546 / 1,345 KiB PSS, 3 processes each | Static byte reductions are not measured PSS. ICF figures precede EHABI correctness fix. |
| GStreamer core / gstbase | −14,716 / −124 B | 0 / 0 B `.text` | Existing `gst-launch-1.0`; prior G0 core 520 KiB/2 PIDs, hash UNKNOWN | TV media pipeline and mapped file identity unconfirmed. |
| Dali3 adaptor | −31,344 B | −65,756 B | Prior G0 1,189 KiB/4 PIDs, **hash mismatch** | Candidate only if actual TV UI uses same Dali version. |

Across the **headed experimental image**, Guarded RELR enabled 1,329 new RELR ELF and paired ELF bytes fell 6,783,840 B; dynamic relocation sections fell 6,918,456 B. The tar.gz download archive grew 117,941 B and Base RPM archive hashes drifted, so this is not a strict single-variable compressed-image result. Safe ICF `.text` sum fell 2,613,884 B in the old policy image, before the EHABI fix. Its download archive grew 459,867 B. Neither observation is a TV product saving. Earlier RPi4 geocoding mapping PSS fell 4,576→1,600 KiB (−65.03%); it is a local historical result, not an all-system or TV effect.

## 2. Fifteen technique conclusions, no result inflation

[Technique matrix](TECH_MATRIX_15.md) provides a separate status and next gate for all 15 requested directions. Three mature tracks carry real experimental evidence: Guarded RELR image static plus limited device observation; old-policy Safe ICF image static plus limited device observation; and multiple component ThinLTO A/B, including the official-root GStreamer pair (157 ELF −107,556 B; main RPM **+3,304 B**; weak `libgstcuda` export difference). ThinLTO platform adaptation is mandatory and its **default-off** configuration is locally prepared for review, while product enablement requires QB worker macros, opt-outs, archives, ABI and real TV workload gates. None of the 15 has TV product E5 acceptance. Kernel ThinLTO, kernel DCE and kernel CodeGen have **no actual TV kernel input or A/B result**. Historical LWE/Bluetooth/EFL experiments are mechanism history only and are not used as TV representatives.

## 3. Internal high-machine build tasks delivered now

[Build guides](../../build_guides/tv_optimization/README.md) contain independent tasks for CoreCLR, GStreamer, Chromium and the TV Kernel. Each has `manifest.json`, a private local-contract example, prepare/baseline/candidate/analyze/collect scripts and a result template. The shared runner uses one frozen Baseline and independent named Candidate checkouts, rejects undeclared argv changes, hashes source/toolchain/dependencies/product manifest, records wall time and peak process resource logs, supports CPU jobs and optional transient user-scope memory bounds, and retains failures and full artifacts locally. Selected-evidence export requires explicit owner approval and has **no network upload**. A tiny host-GCC synthetic self-test completed the runner pipeline; it is **not** a TV build or performance test. Shell/JSON syntax and missing-contract fail-closed checks pass; evidence is `build_guides/tv_optimization/PRECHECK.log` and `SELFTEST.log`.

All four actual internal-machine builds are **UNVALIDATED**. CoreCLR and Chromium still lack verified final build argv and matched dependency roots in this handoff; GStreamer has a workstation-matched package root but its internal-machine environment and TV business use need confirmation. TV Kernel is **BLOCKED** until the owner supplies the actual source/config/boot/module contract. The Guide does not guess commands or copy company source into GitHub.

## 4. Formal change and product status

- The [Guarded RELR formal-branch review package](../comprehensive_delivery_batch_01/task_a_relr/REPORT.md) is on current fetched `tizen_base` `d690b3a...`: independent LLD build PASS, focused lit 1/1, standard `check-lld` 2,557 passed / 624 unsupported / 0 failed. It is **not merged** or product-default enabled.
- The [ARM EHABI ICF correctness patch](../comprehensive_delivery_batch_01/task_b_ehabi/REPORT.md) is independent of the Safe ICF default policy. Focused ARM/All/Safe/PREL31/non-ARM tests passed **6/6**; the complete standard suite passed **2,559**, with 624 unsupported and 0 failed. Corrected old LWE 1.5.11 relink retained −420,064 B ELF and −81,152 B `.text` versus ICF-none; it is not a current TV/image benefit.
- The [ThinLTO default-off Base configuration](../comprehensive_delivery_batch_01/task_c_thinlto/REPORT.md) applies cleanly to current `scm/meta/qb` master, with 16/16 prior macro expansion checks. Unified experimental enable is a separate draft, not activated; GStreamer weak-export ABI and HarfBuzz added `libgcc_s` dependency remain review items.

No Gerrit, upstream, QB or product integration was performed by this handoff. The full [delivery matrix](../comprehensive_delivery_batch_01/DELIVERY_MATRIX.md) distinguishes local packages from merged/approved changes.

## 5. Minimum external inputs to turn this into actual TV evidence

1. Exact TV product build/image ID or package manifest, architecture, loader/libc and a permissible read-only product inventory path; this establishes which shortlisted components actually ship and run.
2. Actual TV Kernel Git URL/commit, frozen `.config`/defconfig SHA-256, module/boot image list, current Clang/LLD argv and product KMI/security requirements.
3. Authorized internal machine access/work volume and actual package/kernel build recipes, toolchain binary hashes, matching dependency locks and owner-approved benchmark/ABI/functional oracles.

Until those inputs arrive, **TV_COMPONENT_AB=BLOCKED, TV_KERNEL_AB=BLOCKED, TV_PRODUCT_BENEFIT=UNKNOWN**. No arbitrary sample count or historic mechanism result is promoted to a product claim. The independent EHABI regression is now closed locally; the next step is external LLD/QB review and owner-populated internal build contracts. The Guide can be pulled immediately for environment filling and syntax review.
