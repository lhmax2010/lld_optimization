# RELR / Safe ICF final validation adjustment

**2026-12-03 checkpoint: BLOCKED for attributable image A/B and device A/B.** Parent Base QuickBuild [1247057](https://quickbuild.tizen.org/build/1247057) was `Running` at the last local read-only status check (`2026-12-03T08:49:50Z`). Its matched Unified headed ARMv7l Baseline has not been published. No build, device deployment, flash, or device measurement was started by this adjustment.

This directory adds only the requested ICF memory-oriented static slice and a narrower device plan. The original [three-image report](../REPORT.md), [parent Base workflow](../../../quickbuild_parent_baseline/REPORT.md), [libgeocoding device pilot](../../../relr_device_pilot/REPORT.md), and their raw evidence remain unchanged.

## Existing attribution boundary

| Finding from existing images | Observation | Status |
|---|---:|---|
| RELR-packed targets | 888,353 in 1,329 runtime ELF paths | Real candidate ELF behavior; full image causal gain UNKNOWN |
| RELR encoding difference | 6,918,456 B relative to ELF32 REL records | Table representation only; not image or PSS saving |
| ICF LWE common-impl `.text` | −316,652 B versus older image | Observational; Base inputs differ |
| ICF same-source/version cohort `.text` | −2,613,884 B | Observational; Base inputs differ |
| Download archive | Old Baseline 575,303,609 B; ICF 577,336,146 B; RELR 576,994,220 B | **Do not attribute** to ICF/RELR |

The old Baseline 1246357 has a different Base and LLVM VCS, so source/version pairing alone does not make the image comparison a single-variable A/B. The final analysis must use the parent-only LLVM `2c661e1c3976c8108987e05049af5cafd665a18d` with matched Base/Unified inputs, and must exclude remaining dependency or package drift from causal totals. Existing QuickBuild [1246356](https://quickbuild.tizen.org/build/1246356) and [1245047](https://quickbuild.tizen.org/build/1245047) are preserved; do not rebuild them.

## New Safe ICF `.data.rel.ro` and page evidence

`icf_relro_pages.py` paired the saved 2,838-entry old Baseline and ICF ELF detail inventories, excluding separate debug files. It produced [icf-relro-page-observations.csv](icf-relro-page-observations.csv): 2,836 same-path ELF pairs, 2,262 same source/version pairs, and 36 pairs with SHA-256-matched saved raw ELF on both sides. Those 36 have actual ARM REL/RELR target counts inside `.data.rel.ro`; the rest are explicitly `UNKNOWN`. All page arithmetic assumes 4 KiB and uses ELF virtual spans/PT_LOAD file extents, **not observed RSS/PSS**.

| Old cross-Base pair | `.data.rel.ro` B | Section span pages | Relocations targeting section | Relative targets | Relocation target pages | PT_LOAD file extent pages | PT_GNU_RELRO covered pages |
|---|---:|---:|---:|---:|---:|---:|---:|
| LWE common-impl Baseline | 660,160 | 162 | 156,684 | 155,231 | 162 | 2,513 | 165 |
| LWE common-impl ICF | 641,560 | 158 | 152,124 | 150,671 | 158 | 2,331 | 160 |
| Difference | **−18,600** | **−4** | **−4,560** | **−4,560** | **−4** | **−182** | **−5** |
| nsjail Baseline → ICF | 123,792 → 123,792 | 31 → 31 | 8,384 → 8,384 | 8,376 → 8,376 | 31 → 31 | 104 → 104 | 31 → 31 |
| libgeocoding Baseline → ICF | 5,368 → 5,368 | 3 → 3 | 901 → 901 | 882 → 882 | 3 → 3 | 1,647 → 1,647 | 3 → 3 |

Within the 2,262 same-source/version cohort, `.data.rel.ro` bytes sum to −23,668 B across 27 shrinking files; none grew by bytes. The *sum of per-file section span page differences* is **+8**, because page alignment and section placement changed (68 files decreased, 79 increased). PT_LOAD file extent pages sum to −1,360 (277 shrink, 1 grows); PT_GNU_RELRO covered pages sum to −11 (92 shrink, 85 grow). These are static per-file mapping capacities and cannot be summed into physical memory savings, especially when many files are never loaded. Relocation counts in the table are target-address counts; full semantic equivalence still requires the matched baseline and ABI/runtime gates.

The LWE observations make `.data.rel.ro` a material ICF endpoint: −4 pages of section span and relocation-target coverage are visible alongside the code reduction. They do **not** prove −4 private dirty pages at runtime. A smaller relocated read-only section can change COW and PSS differently across processes, and relocation targets may move. Sample identity is checked against inventory SHA-256 before target parsing.

## Expected effect and noise before device work

* RELR mainly reduces file-backed relocation metadata that the loader reads. Existing libgeocoding RPi4 pilot measured warm-cache target-library mapping PSS 4,576→1,600 KiB and loading CPU 14.170→9.700 ms approximately; target library Private Dirty remained 1,524 KiB. This is a **single-library, single-test-process** result. The existing cross-Base libgeocoding relocation-table reduction of 3,048,248 B is close to 744 pages by byte division, while observed mapping PSS fell 744 KiB-equivalent pages; this numerical proximity is not page-level provenance or a whole-image forecast.
* ICF can reduce mapped executable pages and, for LWE, related `.data.rel.ro`/relocation-target spans. The old LWE PT_LOAD file extent change is 182 pages (728 KiB of static capacity), including code and other sections; section-specific `.data.rel.ro` span changes by 4 pages. None of these is a measured code RSS, PSS, or Private Dirty delta.
* G0 currently has **zero complete system snapshots**: the authorized `owner` shell cannot read cross-PID `smaps_rollup`/`maps` (see [G0 admission](../../../system_runtime_memory_hotspots/g0/run_20261203/REPORT.md)). Actual mapped process counts, shared-page division and system idle noise remain UNKNOWN. The pilot's ten memory measurements being identical to KiB precision does not establish system-level measurement noise. Freeze realistic detectable effects only after independent G0 and a short device measurement-overhead/noise pilot; keep System PSS auxiliary and do not keep adding repetitions to force significance.

## Continuation gates

1. Use the existing 1247057 watcher/status record. On terminal success, validate Base LLVM VCS, dependency identities, Accelerator and macros as described in the parent workflow. Submit only the already-planned single Unified Baseline if not yet submitted; never duplicate a build.
2. After a matched headed image is published, verify checksum/manifests and reuse the frozen inventory/comparison scripts. Run `icf_relro_pages.py` on the **new Baseline** versus ICF details and saved hash-matched ELF samples. Report `.data.rel.ro`, relocation types/targets, PT_LOAD/RELRO page extents and unmatched cohort separately. If raw ELF for a pair is unavailable, target counts stay `UNKNOWN`.
3. Guarded GC: after matched Baseline publication, perform **one read-only RPM comparison** against available GC RPMs. No new QuickBuild, trace investigation or GC patch change.
4. Device A/B requires separate flash/deployment approval and matched image identity. Follow [DEVICE_AB_PLAN.md](DEVICE_AB_PLAN.md). G0 is Session B's independent current-image read-only work and is not an image A/B leg.

| Gate | Current status |
|---|---|
| Parent Base 1247057 | IN_PROGRESS at last local status check |
| Matched Unified Baseline | BLOCKED |
| Final attributable ELF/RPM/rootfs/image comparison | BLOCKED |
| Historical ICF `.data.rel.ro` static slice | COMPLETE, exploratory cross-Base only |
| G0 memory hotspots and system noise | BLOCKED on device permissions |
| RELR/ICF image-level runtime A/B | NOT_TESTED |
| Product promotion | BLOCKED on matched static, loader/function/security and device gates |

### Reproduction

```bash
python3 experiments/quickbuild_image_validation/p0/final_adjustment/icf_relro_pages.py \
  --baseline-details experiments/quickbuild_image_validation/p0/baseline-elf-details.json.gz \
  --icf-details experiments/quickbuild_image_validation/p0/icf-elf-details.json.gz \
  --baseline-samples experiments/quickbuild_image_validation/p0/samples/baseline \
  --icf-samples experiments/quickbuild_image_validation/p0/samples/icf \
  --output experiments/quickbuild_image_validation/p0/final_adjustment/icf-relro-page-observations.csv
```

The published inventory/code/CSV SHA-256 values are in [SHA256SUMS](SHA256SUMS). The saved raw LWE ELF pair remains in the local experiment workspace (Baseline SHA-256 `6dad4ad6590d376bd54298fceb2648c4178a36849743ce86259af334dca1816f`, ICF SHA-256 `71a689f40848f6a5d3d3c9f6ceee315e25d8a47a2ad392aca2aeaec6c9df9dce`); these large sample binaries are not in the publication clone. Other raw-sample hashes are recorded per row in the CSV. This command does not connect to QuickBuild or a device, and does not run target ELF files.
