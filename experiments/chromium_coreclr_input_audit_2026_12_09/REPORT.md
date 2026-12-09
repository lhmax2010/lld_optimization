# Chromium and CoreCLR: bounded RPi4 build-input audit

**Status: INPUTS PARTIAL; package A/B NOT_TESTED.** The RPi4 headed Baseline 1247737 source manifest pins Chromium `chromium-efl-1.1.144-1` to `ddd1009452ea79f932dc850582fdaa3e9980effb` and CoreCLR `10.0.10-0` to `e47fb9089139ad9a99b80282424fa21636ce535f`. These are RPi4 development inputs; TV source and toolchain identities are separate future integration work. No Chromium or CoreCLR build was launched in this audit.

## What the saved actual logs establish

| Component | Observed build action | Optimization and linker evidence | Gap before a controlled A/B |
|---|---|---|---|
| Chromium | The saved Guarded RELR image log invokes `ninja -j20` for 51,354 tasks; it records `SOLINK ./libv8.so` and `SOLINK ./libchromium-impl.so`, followed by installation into the package. | GN output records `use_lld=true`, `use_thin_lto=true`, Clang 22.1.8 and a Tizen ARM toolchain name. This proves a configuration request, **not** the actual `ld.lld` executable, ThinLTO backend execution or final target flags. | The matching Baseline GN args, full `ninja -t commands` for both DSO, every response file, actual linker path/hash, source/archive and dependency lock. A native→ThinLTO switch is inappropriate until actual backend state is resolved. |
| CoreCLR | The saved Guarded RELR image `%build` exports `CC=armv7l-tizen-linux-gnueabi-clang`, `CXX=armv7l-tizen-linux-gnueabi-clang++`, `AR=llvm-ar`, `RANLIB=llvm-ranlib`. It invokes `./build.sh` for `clr.runtime+clr.spmi+libs.native+host.native`, then `clr.corelib`, `libs.sfx+libs.oob`, and `clr.tools`, with `--arch armel`, Release and `DISABLE_AGGRESSIVE_OPT=true`; the runtime subset also passes `CLR_ADDITIONAL_LINKER_FLAGS=-Wl,-z,relro`. | The log reports `FNO_LTO_AVAILABLE` success, which is a capability check, not proof that production objects use LTO. It does not preserve expanded final `libcoreclr.so` / `libclrjit.so` linker processes and response files. | Matching Dec 3 source and 154-dependency content identities, final compiler/linker argv and object graph, host bootstrap identities, baseline artifact hashes and fixed managed/JIT test workload. |

The two compressed logs are retained locally and identified by SHA-256, without copying their host/build paths into this public report:

| Log | SHA-256 | Relevant line numbers |
|---|---|---|
| Guarded RELR Chromium `chromium-efl.buildlog.txt.gz` | `74a2d3b4ec26256b02c6654983a296728d2df8df07a9ee50474cd6ed17f90f17` | 1511 `%build`, 1737 GN `use_lld`/`use_thin_lto`, 1804 Ninja, 24180/63831 SOLINK |
| Guarded RELR CoreCLR `coreclr.buildlog.txt.gz` | `382c6e072f2a32669b2cda342619fe2472616658acc6de3b658f455696a67bb5` | 294 `%build`, 318 compiler exports, 696/4371/4408/5681 `build.sh` subsets |

The Guarded RELR logs used **Dec 1 Base inputs**, so they are evidence of a working recipe shape, not a 409-style matching dependency lock for Baseline 1247737. Chromium's existing RELR gap report already rules out a precompiled-only explanation for that build but leaves its actual linker/Guard exclusion cause unknown. The RPi4 image's Chromium impl/V8 identity is useful for prioritization, not a substitute for link input capture.

## Next executable work and stop conditions

The owner of an existing matching package build should archive the effective spec/GN or CoreCLR build configuration, source and dependency hashes, final `clang`/`ld.lld` process argv, response files and the exact Baseline output hash **before** changing one variable. Chromium should first verify its requested ThinLTO backend and choose a different independent supported optimization; CoreCLR can consider a default-off ThinLTO Candidate only after its public ABI, bootstrap and EHABI gates are fixed. Reuse the package's own native build commands and dependency root. Stop if any final link input or baseline identity cannot be paired. No `-Oz`, RELR/ICF repeat or whole-image build is authorized by this handoff.

The existing platform Guide manifests have been updated to remove `size_oz`; their remaining nullable local fields are deliberate missing-input gates, not runnable values. Chromium/CoreCLR size, performance, memory, ABI and compatibility gains for a new Candidate are **NOT_TESTED**.
