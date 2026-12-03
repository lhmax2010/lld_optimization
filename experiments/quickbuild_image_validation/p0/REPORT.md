# P0 — QuickBuild 1246357 / 1246356 / 1245047 image validation

**Result: Safe ICF and Guarded RELR both acted on published headed ARMv7l ELF files. Neither candidate has a strict single-variable image baseline. The measured archive size increased in both comparisons. Pure whole-image size, PSS and performance gains remain UNKNOWN.** No QuickBuild, device connection, flash or system change was performed here.

## Priority answers

1. **Baseline comparability:** both candidates use the same Unified input source snapshot and image recipe as 1246357, but the Base Toolchain snapshot differs. Baseline LLVM VCS `de305f2…` is not either patch's parent `2c661e1…`. Each comparison has 66 image RPM NEVR differences, encompassing 574 ELF paths. See [BASELINE_COMPARABILITY.md](BASELINE_COMPARABILITY.md).
2. **Safe ICF actually folds functions:** in LWE common-impl, debug companions have valid `.gnu_debuglink` CRCs. Among function names unique in both versions, 994 candidate same-address groups containing 6,863 names had separate addresses in baseline. This is direct folding evidence for that DSO, not an exact folded-byte count. Its `.text` shrank 316,652 B and ELF shrank 748,952 B in the cross-build comparison. Across the 2,264 same-source/version ELF paths, 561 `.text` sections shrank, none grew, and `.text` summed to −2,613,884 B. Their Base dependencies still differ, so this is strong observational evidence, not a clean A/B estimate.
3. **Guarded RELR actually packs relative relocations:** 1,329 unique runtime ELF files acquired RELR; another 44 RELR payload copies occur in the two boot ramdisks. Every one of the 2,838 same-path runtime ELF files preserves the count of `R_ARM_RELATIVE + decoded RELR targets`; totals are 2,303,748 on each side. RELR expresses 888,353 targets in 188,368 B instead of 7,106,824 B of ELF32 REL records, an **encoding difference of 6,918,456 B**. This is a representation measurement, not a compressed-image or PSS benefit. The 2,264 same-source/version paths have exactly unchanged total `.text` size and −6,918,456 B of dynamic relocation tables, consistent with the packing. Per-target implicit addend semantic equivalence for every DSO remains NOT_VERIFIED.
4. **Whole-image download:** baseline 575,303,609 B; ICF 577,336,146 B (**+2,032,537 B, +0.3533%**); RELR 576,994,220 B (**+1,690,611 B, +0.2939%**). These are published archive measurements across mismatched Base snapshots. Neither supports a claim of net compressed-image saving. `rootfs.img` logical size decreased, but rootfs is one member of the distribution archive.
5. **ABI/security/build:** the same 149 ABI signature differences occur in the 574 changed-version ELF paths for both candidates; zero were found in the 2,264 same-source/version paths. No new loss of GNU_RELRO/BIND_NOW, executable stack, W+X PT_LOAD or TEXTREL was detected by the static scanner. ICF build logs contain **31 new `ld.lld` address-significance warnings** (30 `linux-rpi`, 1 `nsjail`); the associated builds succeeded, but the warning warrants focused review. Device ABI, functionality, security behavior and No-Regression are not tested.
6. **Next decision:** retain both candidate artifacts for a future matched parent-only baseline and a separately authorized true-device image A/B. This evidence supports further validation; it does not authorize a production rollout or prove system memory savings.

## Published inputs and integrity

| Build | Published snapshot | Build state | Download archive SHA-256 | Official checksum |
|---|---|---|---|---|
| [1246357](https://quickbuild.tizen.org/build/1246357) baseline | `20261202.093440` | successful | `1d01cdb731128da04f12a6b175dbe87db63fa8a275bc82dc340d160da3ef4807` | matched |
| [1246356](https://quickbuild.tizen.org/build/1246356) Safe ICF | `20261202.093331` | successful | `643362c7a9939a2c9a32516f1223e22bf802b2feb638ea52c6871d682ddb8223` | matched |
| [1245047](https://quickbuild.tizen.org/build/1245047) Guarded RELR | `20261201.090353` | successful | `834bfeea2ba42f26e15bd573282b0861dce05a77c804dd91f6c0397f3bb968a6` | matched in prior Phase 4A; reused locally |

All three are headed ARMv7l images. Two new archives were fetched only after checking free space; existing RELR archive was reused. Both new `SHA256SUMS` and `manifest.json` records were saved under `raw/`. The previous Phase 4A checksum and archive remain untouched. Baseline and ICF have 1,005 ARM package build logs each; the 1,005 RELR logs remain in the prior experiment. RPM manifest, image file list, `.ks`, `.xml`, source manifests, repository primary metadata and image generation logs are preserved. No disk mount or image write was used; the frozen Phase 4A Python ext4 reader parsed the archives.

The packaged **ARM** `lld` SHA-256 values are baseline `5e06e104f1442f219368821cdd2bc4833553a697e3edd9114d48058d05dfd967` and ICF `83e82a0cc36f2d978c1d1275305717223bbb9642b01e544ed43861eac17976b3` (`toolchain/arm-lld-hashes.json`). These identify RPM contents and are **not** the build host's executed linker. The prior Phase 4A report records its RELR x86_64/accelerator package hashes. Published logs do not capture per-link `execve` or the exact linker-binary hash, so the actual build process binary hash remains UNKNOWN. LLVM VCS in the packaged RPM, local commit parent and candidate behavior are separately verified.

## Measured image and ELF data

The runtime scope is unique ELF files in `rootfs.img` plus `system-data.img`, with hard links counted once and symbolic links excluded. The 159 ELF copies in `ramdisk.img` and `ramdisk-recovery.img` are shown separately; adding them to runtime data measures archive payload copies, **not** additional installed or simultaneously resident processes. ARM ELF32 uses REL with 8-byte entries here; `.rela.dyn` is zero across these inventories. The two non-runtime debug companion files in the runtime count contribute to disk bytes, not loaded pages.

| Metric | Baseline | Safe ICF | ICF Δ | Guarded RELR | RELR Δ |
|---|---:|---:|---:|---:|---:|
| Download archive bytes | 575,303,609 | 577,336,146 | +2,032,537 | 576,994,220 | +1,690,611 |
| `rootfs.img` logical bytes | 1,334,157,312 | 1,327,030,272 | −7,127,040 | 1,325,830,144 | −8,327,168 |
| Runtime unique ELF count | 2,838 | 2,838 | 0 | 2,838 | 0 |
| Runtime ELF bytes | 637,749,724 | 630,762,876 | −6,986,848 (−1.0955%) | 629,548,824 | −8,200,900 (−1.2859%) |
| Installed RPM archive bytes, 1,250 packages | 426,255,079 | 425,781,504 | −473,575 (−0.1111%) | 426,113,623 | −141,456 (−0.0332%) |
| Runtime `.text` bytes | 370,537,090 | 367,862,374 | −2,674,716 | 370,476,258 | −60,832 |
| Runtime `.rodata` bytes | 101,003,761 | 100,967,114 | −36,647 | 101,037,770 | +34,009 |
| `.dynsym` / `.dynstr` bytes | 13,675,104 / 50,462,937 | 13,662,208 / 50,476,937 | −12,896 / +14,000 | 13,662,208 / 50,500,859 | −12,896 / +37,922 |
| `.rel.dyn` bytes | 20,897,352 | 20,854,400 | −42,952 | 13,790,528 | −7,106,824 |
| `.relr.dyn` bytes | 0 | 0 | 0 | 188,368 | +188,368 |
| All dynamic relocation section bytes | 24,601,400 | 24,559,288 | −42,112 (−0.1712%) | 17,683,784 | −6,917,616 (−28.1188%) |
| PT_LOAD file-byte sum | 627,491,870 | 621,011,670 | −6,480,200 | 619,729,554 | −7,762,316 |
| Runtime RELR ELF count | 0 | 0 | 0 | 1,329 | +1,329 |
| Ordinary relative records | 2,303,748 | 2,298,928 | −4,820 | 1,415,395 | −888,353 |
| Decoded RELR targets | 0 | 0 | 0 | 888,353 | +888,353 |

For the **full distribution archive**, including the two ramdisk copies, all three have 2,997 ELF payload copies. ELF payload bytes are 678,165,340 / 670,847,792 / 669,618,052 (baseline / ICF / RELR); dynamic relocation bytes are 25,818,224 / 25,776,648 / 18,817,984; RELR copy counts are 0 / 0 / 1,373. `all-image-summary.json` gives these calculations. No independently published compressed rootfs artifact was identified; the downloaded archive and uncompressed partition member are reported without inventing a compressed-rootfs value. `user.img` is fixed at 524,288,000 B in each archive and says nothing about populated runtime bytes.

## Coverage and component evidence

RELR covers 1,329/2,838 = **46.83% of runtime ELF files**, a denominator including PIE, static/other ELF and debug companions. It represents 888,353/2,303,748 = **38.56% of relative targets**. Another 1,497 runtime ELF files retain ordinary relative records with no RELR. This is **not** Guard-eligible coverage: final argv/response files and input libc identity are unavailable for all files, so eligible and actually relinked denominators are UNKNOWN. `relr-coverage.csv` has per-path target conservation and labels missing link provenance UNKNOWN; the previous Phase 4A coverage file retains static hints and the patch review. GNU ld/gold links and prebuilt/reused RPMs cannot be exhaustively identified from ELF shape. The retained logs show occasional gold use; neither absence of an option in a log nor ELF format alone proves which linker built every file.

The ICF patch in the retained LLVM repo defaults to Safe ICF only for ordinary ARM ELF32 little-endian final links. It skips relocatable/binary output, emit-relocs, CMSE implib, nmagic/omagic, explicit linker scripts and special SECTIONS/PHDRS/MEMORY layouts, and any explicit `--icf` mode. It retains LLD's conservative handling of missing address-significance data. A direct sampled LWE symbol check validates real folding in that output; `icf-coverage.csv` labels other `.text` reductions observational. How many of the 2,838 ELF files were guard-eligible or actually linked by this LLD is UNKNOWN; `.text` reduction alone is not an ICF flag proof.

The Guarded RELR patch's observable architecture/link-mode guard and explicit opt-out precedence are detailed in the frozen Phase 4A report. `DT_RELR`, `DT_RELRSZ`, `DT_RELRENT` and `GLIBC_ABI_DT_RELR` are present for the 1,329 runtime RELR ELF files. Its automatic path requires a retained compatible libc input; actual deployment loader compatibility is a separate test. All decoded RELR streams passed the scanner's format/bounds checks; all 2,838 same-path files conserved the total number of relative targets. Address and implicit addend equivalence after relinking is **NOT_VERIFIED** for the entire image. The prior package-level experiments cover only their named components.

Selected measured ELF reductions (cross-build, bytes): libgeocoding RELR −3,048,140 (same `.text`, relocation −3,048,248); LWE common-impl RELR −1,233,888 (same `.text`, relocation −1,233,988); LWE common-impl ICF −748,952 (`.text` −316,652); OpenUSD `libusd_usd` ICF −351,392 (`.text` −198,664). Some ELF paths grew in both comparisons, including libcrypto.so.3 and openssl, largely within changed-version RPMs; these are observational negative size deltas, not demonstrated RELR/ICF regressions. Full TOP 30 decrease/increase and dynamic relocation tables are in `top30-improvements.md`; RPM archive TOP 30 is `rpm-top30.md`. Chromium, TTS, gRPC and TFLite appear in the per-ELF CSV and must not be assigned inferred gains when their own link provenance is unknown.

## Side effects and limits

The two candidate image manifests have exactly the same 66 NEVR changes versus baseline. All 149 detected ABI signature differences are confined to this changed-version cohort; none occur in the 2,264 same-source/version paths. This supports a clean **sampled/paired ABI signature result** for the stable cohort, while full image ABI compatibility remains INCONCLUSIVE. The new `GLIBC_ABI_DT_RELR` need is expected and must be honored by the actual loader. Build log link probes can emit nonfatal errors; successful package builds are not inferred from absence of those lines. ICF introduces 31 new address-significance warnings in linux-rpi/nsjail, meaning ICF deliberately declines to fold potentially unsafe sections. Both published images completed successfully and expose 1,005 succeeded ARM package logs each; a complete failed/skipped-package accounting is **UNKNOWN** from that log index alone. Other architectures and runtime behavior are outside this claim. `build-diagnostics.json` and gzipped raw logs preserve the evidence.

The static scanner found zero new losses of GNU_RELRO/BIND_NOW, new W+X PT_LOAD, TEXTREL or executable-stack flags. It does not prove security feature behavior, constructors, plugin discovery, dynamic loading, or functionality. `.text` and PT_LOAD bytes are file/layout measures; no System PSS, Private Dirty, Shared Clean, SwapPss, boot time or application latency were measured on these images. The prior libgeocoding device pilot is **single-component** evidence and cannot be extrapolated to the full image.

## Status

| Validation | Status | Reason |
|---|---|---|
| BUILD_IDENTITY | PASS | Published snapshots, source manifests, LLVM RPM VCS, recipes and checksums established; actual per-process linker hash UNKNOWN. |
| BASELINE_COMPARABILITY | BLOCKED | 1246357 is not the patch parent and 66 RPM NEVRs differ. |
| SAFE_ICF_FOLDING | PASS | Direct debug-linked LWE same-address groups; no all-image eligible denominator. |
| GUARDED_RELR_EFFECT | PASS | 1,329 runtime RELR ELF, tags/ABI need and conserved relative-target counts. |
| IMAGE_SIZE_OPTIMIZATION | INCONCLUSIVE | Archive grew in both comparisons; Base mismatch prevents attribution. |
| ELF_SIZE_OPTIMIZATION | INCONCLUSIVE | Measured reductions, but no clean whole-image control. |
| RELOCATION_VALIDATION | INCONCLUSIVE | RELR format/counts pass; full implicit-addend semantic equivalence not proved. |
| ABI_COMPATIBILITY | INCONCLUSIVE | Stable cohort signatures pass; changed-version cohort and target loader unverified. |
| SECURITY_COMPATIBILITY | INCONCLUSIVE | Static hardening flags show no regression; runtime security untested. |
| BUILD_REGRESSION | INCONCLUSIVE | Both candidate builds succeeded; 31 new ICF warnings need review. |
| RUNTIME_MEMORY | NOT_TESTED | No device test or image deployment. |
| RUNTIME_PERFORMANCE | NOT_TESTED | No device test or image deployment. |
| FORMAL_NO_REGRESSION | NOT_TESTED | Requires matched build and real-device functional/security/performance evidence. |

Next: obtain a non-optimized parent-only build matched to both candidates, review ICF warnings and changed-version ABI cohort, then use [device-validation-plan.md](device-validation-plan.md) and [flashing-guide.md](flashing-guide.md) after separate deployment authorization. Run G0 idle sampling during the Baseline device leg. Do not sum ELF reductions into PSS or claim a rootfs byte change equals final compressed download savings.
