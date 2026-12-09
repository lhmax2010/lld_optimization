# CoreCLR / CLR JIT TV multi-candidate build handoff — UNVALIDATED

A read-only TV board check confirms CoreCLR is installed. Its exact private product version/source revision differs from the headed ARMv7l 1247737 CoreCLR 10.0.10 reference. The old exact-hash G0 mapping and RELR/ICF image deltas are historical, **not TV product savings**. `manifest.json` retains these reference identities under `historical_reference_*` only.

The internal owner supplies the exact installed-package manifest line hash, source revision mapped to a clean immutable Git checkout, frozen spec/build configuration and dependencies, actual Clang/LLD binaries and complete build argv. The Guide refuses to use the headed reference commit as the TV source. `elf_relpaths` should include the product's `libcoreclr.so` and `libclrjit.so`; output paths are owner-supplied and must not be guessed.

Use one shared Baseline and isolated one-variable Candidates: `thinlto`, `outliner`, `global_function_merging`, `wpd`, `size_oz`, `hardware_divide`, `visibility` or `dso_dependency`. Start only a variant supported by the actual source and workload. WPD requires a proved closed class hierarchy; ThinLTO must preserve public/native archive contracts and prove backend execution; Visibility/DSO changes require exported API, reflection, plugin and dependency closure; Outliner/GFM require EHABI and linked-net checks; hardware divide requires all deployed CPU/ISA variants. Never combine named variables. Reuse previous RELR/ICF data without rebuilding ordinary packages.

Run `../README.md` after the private contract is filled. Managed startup/JIT, ABI, EHABI, exceptions, security and TV workload memory/performance remain separate gates. This Guide has not built the TV CoreCLR package.
