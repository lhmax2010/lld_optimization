# CoreCLR / CLR JIT multi-candidate build handoff — UNVALIDATED

The headed ARMv7l 1247737 image installs CoreCLR 10.0.10 from `platform/upstream/dotnet/runtime#e47fb9089139ad9a99b80282424fa21636ce535f`; the official SRPM identity is in `manifest.json`. Existing G0 exact-hash mapping observed `libcoreclr.so` 2,546 KiB and `libclrjit.so` 1,345 KiB PSS in three processes each. RELR/ICF image effects are recorded in the TV focus CSV. **This does not establish that a specific TV product ships or exercises CoreCLR.**

Use this as one shared Baseline with named, independent Candidate checkouts (`thinlto`, `outliner`, `size_os_oz`, `visibility`). Begin with **one** owner-approved variant. ThinLTO must preserve public native archive and strict exported-symbol contracts; Outliner needs EHABI and call-overhead checks; Visibility needs full `dlopen`/SDK consumers. Do not combine flags. Existing RELR/ICF image results are reused, not rebuilt here.

The exact CoreCLR build argv, matched dependency lock, actual LLD linker process, .NET workload, product package manifest and source checkout are **not supplied** in this workspace. Fill `manifest.local.json` from the example using the owner’s verified build recipe. The script refuses to build until those fields and the sole Candidate delta are present. `elf_relpaths` should include `libcoreclr.so` and `libclrjit.so`; `rpm_relpaths` should list the matching produced RPMs under each variant output directory. Do not invent paths: use the owner’s actual output layout.

Run `../README.md`’s sequence. After static analysis, the owner must separately run managed startup/JIT and exception tests, dynamic ABI/EHABI, security checks and real TV performance/memory A/B. Until then, this Guide and all variants are **UNVALIDATED**.
