# Chromium/Web runtime TV multi-candidate build handoff — UNVALIDATED

A read-only TV board check confirms Chromium is installed. Its private product revision differs from the headed 1247737 reference, where G0 measured `libchromium-impl.so` 21,840 KiB PSS and `libv8.so` 6,892 KiB. Those are **not TV mappings**. The headed-image GN request for ThinLTO also does not prove the TV build actually ran a backend.

The internal owner must supply the exact TV package line hash, source revision mapped to a clean immutable checkout, GN/spec/dependency configuration hashes, actual Clang/LLD identities, final linker argv/response files, Link Map and a fixed web workload. Candidate names are `thinlto_if_native`, `outliner`, `global_function_merging`, `wpd`, `size_oz`, `hardware_divide`, `visibility` and `dso_dependency`. ThinLTO is eligible only after proving the Baseline native; WPD needs closed-world C++ hierarchy; Visibility/DSO need full web/plugin/SDK consumer closure. One shared Baseline and one variable per isolated Candidate; preserve CPU, security, RELR/ICF and all unrelated flags.

Follow `../README.md` after owner admission. Web process, JS, media, plugin, ABI/EHABI and security tests are separate. The historical Chromium RELR coverage gap remains a distinct policy investigation; this Guide has not built the TV Chromium package.
