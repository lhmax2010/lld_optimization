# Dali2 TV UI multi-candidate build handoff — UNVALIDATED

A read-only TV check confirms Dali2 adaptor and related UI packages are installed. The exact product NEVR, internal source revision and build ID remain in an approved local record, **not this public guide**. The older headed-image Dali3 RELR/ICF figures are historical evidence for a different component and must not be reported as Dali2 savings.

## Actual input contract

The internal owner must map the installed Dali2 RPM's source revision to an immutable Git mirror commit, preserve the original package spec/patches and UI plug-in configuration, then supply `manifest.local.json` with: approved TV product identity JSON and exact package-entry hash; source checkout/commit and any source archive hash; frozen spec/GBS/feature-config file hashes; matching dependency lock; actual Clang/LLD/llvm-readelf binary hashes; full Baseline argv; exact output paths; and a fixed UI workload. A generic headed source package or Dali3 checkout is invalid. `prepare.sh` refuses missing/mismatched fields.

## One shared Baseline, one variable per Candidate

Add only the Candidate being executed to the private `variants` object. Candidate argv must equal Baseline after removing the declared one-variable tokens, or the owner supplies a hash-pinned, reviewed one-variable patch with identical argv. Keep target CPU/ISA, optimization level, RELR, ICF, SDK exports, plugin list and dependencies fixed unless that property is the sole named variable.

| Candidate | Required precondition and single variable | Stop condition |
|---|---|---|
| `thinlto` | Baseline uses native objects; enable ThinLTO for compile and final link, confirm bitcode/index/backend and same original optimization intent. | Existing LTO, mixed/public archive incompatibility, export or EHABI change without owner acceptance. |
| `outliner` | Apply `-moutline` only to eligible Dali2 compile units; prove helper/callsite changes. | Call overhead, ARM unwind or exception regression. |
| `global_function_merging` | Require actual repeated IR/function evidence and a supported LLVM pass path. | No linked net win or EHABI/ABI conflict. |
| `wpd` | Require an owner-proved closed-world class hierarchy and ThinLTO backend/devirtualization remarks. | Cross-DSO/plugin vtable or public C++ ABI can be extended externally. |
| `size_oz` | Compare original optimization level with `-Oz` as the sole variable. | UI latency, code residency or size regresses beyond the frozen product gate. |
| `hardware_divide` | Require supported ARM CPU/ISA across all TV SKUs and actual divide hotspot. | Any incompatible CPU/softfp target or slower measured workload. |
| `visibility` | Require full SDK, `dlsym`, reflection and plugin consumer inventory. | Required export/version disappears. |
| `dso_dependency` | Change only one verified unnecessary link dependency; keep constructor/implicit-load behavior. | Loader or feature regression. |

The Guide does not prescribe guessed Meson/CMake/spec commands. Use the exact product recipe in `baseline_argv` and Candidate argv/patch. Run `../README.md`'s sequence after all inputs are verified. Static size analysis is automatic; dynamic ABI, EHABI, UI animation/frame pacing, plugin loading, security and real TV memory/performance remain separate gates. No device or large build was run for this Guide.
