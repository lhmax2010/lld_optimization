# P0 Chromium RELR coverage gap — read-only convergence

**Result: Chromium is a confirmed Guarded RELR coverage gap; the specific exclusion cause is UNKNOWN without its final Ninja link argv, response files, and actual `ld.lld` identity.** No Chromium/LLVM source or image was changed; no build or device command was run.

## Why this matters, and what is already proven

The [G0 RPi4 snapshot](../../../system_runtime_memory_hotspots/g0/run_20261203_root/REPORT.md) measured `libchromium-impl.so` at **21,840 KiB mapping PSS**, 5,808 KiB Private Dirty, 6,940 KiB executable-mapping RSS in one mapped process. The device file SHA-256 `a9bfe6fd60e1fa695904a22fef8fa02f9e79983424f08a715098926f3563b1ad` matches all three saved headed images. The [Guarded candidate ELF inventory](../../../guarded_relr_image_validation/1245047/candidate-elf-inventory.csv) gives **933,184 R_ARM_RELATIVE**, `.rel.dyn` **7,568,768 B**, no `.relr.dyn`/DT_RELR. `libv8.so` is also unchanged, with 29,111 ordinary relative relocations and no RELR. These are verified file identities and format counts, not a predicted PSS gain.

The candidate source manifest pins `platform/framework/web/chromium-efl` to `ddd1009452ea79f932dc850582fdaa3e9980effb`. [Focused build-log excerpts](EVIDENCE_EXCERPTS.md) show `%build` at line 1511, `ninja ...` at 1804, `SOLINK ./libv8.so` at 24180, `SOLINK ./libchromium-impl.so` at 63831, and installation of that output into the RPM at 64325. Thus **precompiled-only** and **package not rebuilt** do not explain this output. The package was rebuilt from the same source revision and NEVR `1.1.144-1`; its [RPM archive SHA](../../../guarded_relr_image_validation/1245047/rpm-selection.json) differs from the old reference (`6ff0ea5d...` versus `385918ba...`). However [15/16 same-path Chromium ELF SHA values](../relr-elf-pairs.csv) are unchanged; `libchromium-ewk.so` is the one differing ELF, by 16 bytes with unchanged `.rel.dyn`. The main impl and V8 are byte-identical, which proves no RELR effect on them but does not identify why.

The same log records `is_clang=true`, `use_lld=true` in GN output (line 1737), Clang 22.1.8 and LLVM 22.1.8 package NEVRs, and no expanded final linker command. The saved same-revision Chromium GN source adds `-fuse-ld=lld` when `use_lld` is true (lines 471–474; [excerpt](EVIDENCE_EXCERPTS.md)). This is strong **configuration intent**; the actual linker executable path/hash, target-specific flags, and response file contents remain UNKNOWN. The existing Orderfile source-provenance index contains a Chromium build-log reference, but its saved real-link argv/response files in this workspace concern FFmpeg `libavcodec`, not Chromium. [Exact handoff request](ORDERFILE_INPUT_REQUEST.md) records the missing artifact contract.

The Guarded RELR actual patch ([predicate excerpt](EVIDENCE_EXCERPTS.md)) requires ARM ELF32LE, shared link, ordinary layout, no explicit packing override, and a *retained link-input* `libc.so.6` with `ld-linux.so.3` and `GLIBC_ABI_DT_RELR`. The candidate Chromium ELF is ARM ELF32 ET_DYN with SONAME and direct DT_NEEDED `libc.so.6`. Candidate image libc has NEEDED `ld-linux.so.3` and defines `GLIBC_ABI_DT_RELR`. Those **output-side** observations do not prove the actual linker consumed that libc file, that `file->isNeeded` was true at the Guard decision, or that no special-mode/explicit flags were present in a hidden response file. The source's `--pack-dyn-relocs=relr` branch is guarded by `is_chromeos_device`; the logged target is Tizen ARM, so that source branch is not an observed explicit request. No `pack-relative-relocs`, `nopack-relative-relocs` or `--pack-dyn-relocs` string appears in the retained build log, but Ninja prints only `SOLINK`, not the complete command.

## Cause classification

| Hypothesis | Evidence | Decision |
|---|---|---|
| Precompiled `libchromium-impl.so` copied without link | Candidate log has `SOLINK` and installs `out.chrome.../libchromium-impl.so` | **Ruled out for this build output** |
| Chromium package or target not rebuilt | 51,354 Ninja tasks; target `SOLINK`; candidate RPM differs | **Ruled out** at target action level; source/object and linker content still need identity |
| GNU ld/gold instead of modified LLD | GN declares `use_lld=true`; source adds `-fuse-ld=lld`; final process argv/path absent | **UNKNOWN**; configuration favors LLD but is not process proof |
| Explicit opt-out or packing override | No option in visible log; target-specific argv/rsp absent | **UNKNOWN** |
| Guard architecture/link-mode exclusion | ARM32LE ET_DYN with SONAME and `SOLINK` | Architecture consistent; actual `-shared` and all special-mode arguments **UNKNOWN** |
| Guard libc/loader compatibility exclusion | Output needs libc; candidate image libc has loader NEEDED + ABI verdef | Actual retained **link-input** libc identity/liveness **UNKNOWN** |
| Patched LLD available in Base but Chromium used another binary | Base source VCS is guarded LLVM `3bf2e511...`; candidate image has 1,329 RELR ELF | Per-Chromium actual linker binary/hash **UNKNOWN** |

The identical Chromium impl hash across Baseline, Safe ICF and Guarded RELR is consistent with both an unmodified linker path and a Guard exclusion; it does not distinguish them. It also means **neither existing candidate can be credited with Chromium Idle memory savings**. G0 found libgeocoding, LWE common and nsjail absent from three Idle snapshots, so their package-level gains need explicit business-load scenarios.

## Minimal safe resolution

1. Obtain the *same source revision* GN/Ninja `libchromium-impl.so` and `libv8.so` final command, all response files, `clang -###` expansion or logged linker process argv, executable path and SHA-256, plus actual link-input libc path/hash and `ld.lld` VCS. Capture these from the Orderfile Session's existing artifacts if present. No rebuild is authorized in this round.
2. Classify the first failing Guard predicate from those inputs. If Chromium called another linker or an unpatched `ld.lld`, use the already guarded toolchain through the component's build configuration in a future controlled **package-only** A/B; do not alter the Guard. If a special link mode, explicit opt-out, or incompatible/absent libc input caused exclusion, keep the protection and analyze the component-specific reason before any change. Do not add a libc dependency merely to trip the Guard or weaken loader, libc, special-script or opt-out checks.
3. A future candidate must preserve Chromium source/dep/link inputs and change only the proven linker path or one narrowly approved RELR option. Require actual argv evidence, `.relr.dyn`/DT_RELR/GLIBC ABI, decoded target conservation, implicit-addend validation, ABI/security diff, and isolated loader plus Chromium web workload smoke. Until then **no safe automatic Guard-policy change is justified**.

## Matching Baseline and device decision

Parent Base QuickBuild [1247057](https://quickbuild.tizen.org/build/1247057) became **Successful**. The existing one-shot `check_base_status.py` read back the published 251-project Base source manifest at `2026-12-03T09:41:00Z`: LLVM VCS exactly matches parent `2c661e1c3976c8108987e05049af5cafd665a18d`, inherited Base ID is `tizen-base-toolchain_20261030.061318`, and `ready_for_unified_precheck=true`. A further [read-only Base precheck](parent-base-precheck.json) verified the official RPM repository primary checksum, 1,704 RPM entries, the same 131 LLVM dependency slots, `clang-accel-x86_64-armv7l-0.4-2.2`, and identical LLVM CFLAGS/CXXFLAGS/LDFLAGS hashes against both candidate Base builds. Both 251-project source manifests differ from parent only at LLVM. Base output RPMs still have 746 checksum differences against each candidate, with 5 NEVR differences versus ICF and 0 versus RELR. This is **input compatibility evidence**, not proof of byte-identical Base outputs or a final image single-variable A/B.

Its planned single Unified Baseline is **not yet launched/published**; the current round explicitly forbids an extra QuickBuild, so none was triggered. Unified output/package identity checks remain pending. The [updated device acceptance matrix](DEVICE_ACCEPTANCE_MATRIX.md) adds Chromium WRT/webview and explicit geocoding/LWE/nsjail loading, with RELR and ICF direct endpoints separate from auxiliary System PSS. Chromium RELR A/B is **BLOCKED** under the existing images because the Chromium ELF is identical and RELR absent on both sides.

### Read-only evidence commands

```bash
zcat experiments/guarded_relr_image_validation/1245047/logs/candidate/chromium-efl.buildlog.txt.gz | sed -n '1730,1740p;63825,63836p;64320,64328p'
readelf -dV experiments/guarded_relr_image_validation/1245047/samples/candidate/18760-libchromium-impl.so
readelf -dV experiments/guarded_relr_image_validation/1245047/samples/candidate/1244-libc.so.6
sha256sum experiments/guarded_relr_image_validation/1245047/samples/{baseline,candidate}/18760-libchromium-impl.so
rg -n 'use_lld|pack-dyn-relocs' Orderfile/evidence/source-provenance/chromium-ddd1009/build/config/compiler/BUILD.gn
```

[Evidence SHA-256](EVIDENCE_SHA256.txt) binds the source snippets, logs, patch, sample ELF and G0 inventory used here. Large sample ELF and some compressed logs remain in the local workspace and are not duplicated in the publication clone; their hashes permit identity checks against the preserved experiment evidence. The report does not infer the compiler/linker invocation solely from ELF shape.
