# Development input status versus future TV integration

The current optimization Baseline is **RPi4 headed 1247737**, with Base `20261203.022926` and Unified `20261203.094314`. `build_guides/tv_optimization/rpi4_admission/reference-identity.json` binds its verified archive hash and selected installed package versions. The actual TV product is used only to select important component families; its private source/config/toolchain is not required now.

| RPi4 development target | Installed version / source commit | Reusable input | Remaining package-level admission | Status |
|---|---|---|---|---|
| Dali adaptor | 3.0.0-1 / `d83b5df...` | Baseline image ELF; official matching SRPM/spec; 459 installed dependency NEVRAs; controlled GBS Baseline, ThinLTO and Outliner RPMs; historical Oz RPM retained; actual Clang/LLD hashes, 454 paired compile argv and final link traces | ThinLTO external consumer ABI, Outliner EHABI semantics, UI/graphics/plugin function and runtime measurements; no further Oz work | SOURCE/BUILD PASS; product validation pending |
| RPi4 Kernel | 6.12.80 / `42aeefac...` | Official Dec 3 source/development/boot RPM checksums, original spec/tarball, `.config`, `zImage`, `Module.symvers` and compiler-version metadata verified. ARM32 ThinLTO Kconfig capability absent. | Source checkout, actual Clang/LLD binary hashes, full build argv/root, DCE linker-script audit and module/KMI acceptance | SOURCE/CONFIG PASS; ThinLTO BLOCKED; other BUILD pending |
| GStreamer | 1.24.11-42 / `246a202e...` | Matched 409/409 dependency A/B RPMs, bitcode/backend, command logs, source archive and GBS config | Weak export ABI owner review and real-device workload; no need to rebuild prior pair | BUILT; product validation pending |
| Chromium | 1.1.144-1 / `ddd10094...` | Baseline image ELF and source revision | GN final argv/response files, build root, actual ThinLTO state and baseline artifact provenance | PARTIAL |
| CoreCLR | 10.0.10-0 / `e47fb908...` | Baseline image ELF and source revision | Exact build root/argv, archive/ABI contract and fixed workload | PARTIAL |

**Future TV integration:** after TV LLD adaptation, obtain TV version/source/config/toolchain/loader identities and rerun matched product validation. The TV board confirms installation of the corresponding families but provided no trustworthy runtime performance or PSS measurement. RPi4 results must never be relabeled as TV product gains.
