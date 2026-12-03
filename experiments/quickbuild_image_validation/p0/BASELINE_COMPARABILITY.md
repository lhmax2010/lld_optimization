# QuickBuild 1246357 baseline identity and comparability

## Inputs

| Evidence | 1246357 baseline | 1246356 Safe ICF | 1245047 Guarded RELR |
|---|---|---|---|
| Build state | successful | successful | successful |
| Published headed ARMv7l snapshot | `20261202.093440` | `20261202.093331` | `20261201.090353` |
| Unified *input* snapshot | `20261127.023012` | same | same |
| Unified source manifest | 1,028 projects | identical | identical |
| Modified package list | same SHA-256 `4be51275ada33979ae008fcb77377460433bdf0b110429c38b47260a923b093c` | same | same |
| Base Toolchain snapshot | `20261127.122133` | `20261202.015614` | `20261201.012629` |
| Base source manifest | 251 projects | LLVM only differs | LLVM only differs |
| LLVM VCS in built RPM | `de305f2c4de2721c7aeb5a677cd0ee32c3be505c` | `96bcbbe63379f1cb45e1c08f3ff7aa98abcb6a90` | `3bf2e511e562a4b434ebe0cfffc84fb694c897f5` |
| LLVM candidate parent | N/A | `2c661e1c3976c8108987e05049af5cafd665a18d` | `2c661e1c3976c8108987e05049af5cafd665a18d` |
| LLVM ARM RPM release | `22.1.8-2.3` | `22.1.8-3.1` | `22.1.8-3.1` |
| glibc RPM release | `2.40-1.14` | `2.40-1.15` | `2.40-1.15` |
| dali-adaptor VCS | `d83b5df23341f62d9860d1fd5eff81c8a8f592d9` | same | same |
| Image package manifest | 1,250 entries | 66 NEVR differences, no source VCS differences | same 66 differences |
| Image recipe after substituting snapshot IDs, dates and UUIDs | reference | identical | identical |

The Safe ICF and Guarded RELR LLVM commits both descend directly from `2c661e1…`. The baseline `de305f2…` is **not** that parent. Source manifests alone do not freeze binary dependencies: 66 image RPM NEVRs differ, 574 ELF paths belong to those RPMs, and 897 RPM archive hashes differ in each comparison. The baseline `clang-accel-x86_64-armv7l` RPM is `0.4-2.2`, versus `0.4-2.3` in both candidates; the build toolchain packaging is another uncontrolled difference.

The 149 detected ABI signature differences in each comparison occur **only** among the 574 ELF paths in changed RPM versions. The path and difference-category sets are the same for both candidates (125 DT_NEEDED, 25 export, 1 version-definition differences; categories overlap). No ABI signature difference was detected in the 2,264 same-path, same-package-version, same-source-VCS ELF cohort. The selected `libphonenumber` and LWE source RPM CPIO payloads are byte-identical across all three snapshots. The `dali3-adaptor` embedded tarball and spec are also identical, although its outer source RPM and CPIO stream bytes differ; see `source-payload-evidence.json`.

| Comparison | Strict single-variable image A/B | Permitted inference |
|---|---|---|
| 1246357 → 1246356 | **NO** | Exploratory image deltas; ICF folding directly demonstrated in a debug-linked LWE DSO; same-source cohort code-size changes are strong evidence, not a causal whole-image estimate. |
| 1246357 → 1245047 | **NO** | Exploratory image deltas; RELR tags and exact decoded relocation target conservation demonstrate packing; the encoded relative-record saving can be measured independently of archive compression. |
| 1246356 ↔ 1245047 | **NO baseline** | Both have the same Unified input and image RPM manifest, but one has Safe ICF and the other Guarded RELR. This is not a no-optimization control. |

The required clean baseline is an otherwise identical build with LLVM at `2c661e1…`, the same Base dependencies, build macros, accelerator, Unified input, package versions and image recipe. It has **not** been built in this task. A future matching baseline should also preserve the package manifest and record effective linker argv for representative targets. No new QuickBuild was started.

Evidence: `inputs-comparison.json` from `scripts/check_inputs.py`, `raw/*-source-manifest.xml`, `raw/*-base-primary.xml.gz`, `raw/*-images_tizen-headed-armv7l.{packages,ks,xml}`, the previous Phase 4A candidate raw data, `sources/`, `toolchain/`, `*-rpm-pairs.csv`, `*-elf-pairs.csv`, and the candidate commits in `experiments/phase3b-quickbuild/repository.git` and the preserved Phase 4A patch. The published build repositories and manifests, rather than task names, establish the LLVM identities. Actual per-process `execve` linker binary hash is **UNKNOWN** because build logs do not record it.
