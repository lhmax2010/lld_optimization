# ThinLTO local admission, 2026-12-07

Base: research repository `10471cc132e37a99214453d3351c5a17a9c34bf1`. Scope is a bounded local admission exercise. **No QuickBuild, device test, LLVM source edit, or global default change was made.** Prior three-package A/B, 16 macro cases, and optimization-mechanism results remain the source of those conclusions.

## Decision

| Gate | Status | Reason |
|---|---|---|
| Meson compile/link propagation | PASS | Real libdrm Meson target built under the existing read-only ARMv7l GBS root. |
| Meson ThinLTO backend | PASS | Actual Clang/LLD 22.1.8 process trace, five bitcode inputs, ThinLTO index and five native backend objects. |
| Meson native opt-out | PASS, local probe | Macro-derived disabled flags yielded five native objects and no ThinLTO index/backend objects. A full RPM/spec build was not run. |
| Public archive discovery and classifier | PASS, metadata/sample scope | Current Base/Unified filelists joined to primary metadata; native/bitcode/mixed fixtures and one real protobuf archive checked. All delivered archives have **not** been opened. |
| Initial opt-out inventory | PASS, enumeration | 56 current Unified ARMv7l source-package rows with VCS, reason, location and release condition in `OPT_OUT_CONFIG.csv`. |
| Initial opt-out application | BLOCKED | Three current-source spec patches are ready; 52 other spec patches are not staged and one historical GCC/gold path needs current-link verification. No package owner changes were made. |
| QB result analyzer | PASS, local self-test | Nine evidence cases classified; a build log request alone remains UNKNOWN. It is not a live QB test. |
| **LOCAL_READINESS** | **BLOCKED** | Source-level opt-outs for remaining public archive producers and known link paths must be materialized and reviewed before project opt-in. |
| **QB_READINESS** | **BLOCKED** | Above opt-outs plus actual QB project-config branch/overlay, toolchain identity, rebuild set and archive/ABI gates remain external integration conditions. |

## 1. Meson representative package

Current Base snapshot `20261203.022926` libdrm SRPM `libdrm-2.4.131-1.1.src.rpm`, SHA-256 `25c40c0e16fec1e7e10991c2a32fd9cb23b773e2ee31fcc33284e9d17ad5fb36`, was used with its five distribution patches. Meson `1.9.1-1.15` RPM was fetched from the same Base snapshot; its official primary-metadata SHA-256 `49990ad9aeceb79508e1b09783fe4f5329410d811a3ac713ff5ffbad54e907da` matched. The existing LWE GBS root supplied compiler and dependencies; it was bound read-only in Bubblewrap. Meson was projected from a private RPM extraction. The network namespace was isolated. `ninja -j1` built only `libdrm.so.2.131.0`, not a complete RPM.

`meson-libdrm/{enabled,optout}/setup.command.json`, `build.command.json`, `build.execve.log` and stdout/stderr are the actual command evidence. Meson identified `clang 22.1.8` and `ld.lld 22.1.8`; the trace contains `ld.lld` execution. The analyzer measured the actual `ld.lld` binary SHA-256 as `9ecd1893b14dd19d8ffb8b582e48c1a4f1019b45019e1851e227c55b9ba57405` for both variants. Enabled compile and link commands carried `-flto=thin`; the link also carried `-Wl,--thinlto-jobs=1`. The diagnostic `-Wl,--save-temps` was added to the enabled link solely for backend evidence.

| Local probe | Setup/build | Input objects | Backend evidence | Final linker |
|---|---:|---|---|---|
| ThinLTO enabled | 0 / 0 | 5 LLVM bitcode | `libdrm.so.2.131.0.index.bc` and 5 native `.lto.*.o` | actual LLD 22.1.8 |
| Package opt-out flags | 0 / 0 | 5 native ARM ELF | no ThinLTO index/backend output | actual LLD 22.1.8 |

The opt-out probe used the previously validated macro output for `%_lto_disable 1`. It did not modify libdrm's published spec. This validates Meson's environment flag propagation, not full RPM integration or size benefit. The two final ELF sizes are deliberately **not** presented as an optimization A/B because the diagnostic link differs and there was no controlled RPM comparison.

## 2. Public static archive boundary

`inventory_archives.py` joined official snapshot primary/filelists metadata (source URLs and SHA-256 in `repo-filelists/sources.json`) for ARMv7l/noarch. It found 2,770 delivered `.a`/`.o` file entries, 110 binary RPM names and 80 source packages: 34 Base and 46 Unified. Base project ThinLTO remains off. `archive-audit/delivered-archives.csv` records each delivered path, RPM and source identity; `source-packages.csv` drives the Unified opt-out list. A delivered static/devel path is a public link-input risk, while build-tree archives in `internal-link-input-example.json` are internal until an RPM ships them. Filelists prove *delivery*, not member format or downstream compatibility.

`scan_archive.py` classifies every ar member and directly delivered `.o` as native ELF, LLVM bitcode, mixed or unknown; duplicate GNU ar member names are handled by occurrence number. The inventory contains 2,718 `.a` and 52 `.o` file entries. Synthetic native, bitcode and mixed archives plus direct native/bitcode `.o` passed classifier tests. A cached protobuf-devel RPM supplied `libupb.a`: all 61 inspected members were native ELF; this is a sample only. Thin archives and missing/oversized members remain UNKNOWN. First-round policy is to keep public `.a`/`.o` producers native; this **is not yet enforced** for all packages. No FatLTO or archive conversion is introduced. An actual QB artifact with public bitcode/mixed members blocks promotion.

## 3. First-round opt-outs

`OPT_OUT_CONFIG.csv` is the source/VCS-pinned implementation manifest, not a claim that all source changes landed. It has 56 rows: 46 Unified archive producers, three current-source policy patches, six additional historical explicit `-fno-lto` producers, and angle's historical GCC/gold route. One archive producer, flatbuffers, also had historical `-fno-lto`, so it is one row. The prior command index is scoped to QuickBuild 1246357; `optout_specs/legacy-flags.csv` marks current source flag state **NOT_REVALIDATED**. Only a future actual build can confirm flags and links. Packages absent from the current snapshot are excluded.

The ready patches add exactly `%global _lto_disable 1` after `VCS:` in current-source specs for lightweight-web-engine 1.6.0, libphonenumber 7.0.6 and tpk-backend 1.11.6. Original/candidate hashes and patches are in `optout_specs/`. Existing LWE `-fno-lto` and tpk-backend Full LTO remain unchanged. The tpk-backend source CMake release configuration itself contains `-flto`; its new opt-out disables only injected project ThinLTO. `rpmspec --parse` with current local macros showed `-flto=thin` and `--thinlto-jobs=1` in the enabled case, and neither in the opt-out case. This is a spec-expansion check, not a package build.

For the 46 archive producers and other unpatched rows, the exact required implementation is source-spec `%global _lto_disable 1` before macro expansion, pinned to `OPT_OUT_CONFIG.csv` source VCS; project owner must stage/review those source patches or provide a proven package-scoped QB override. `stage_optout.py SOURCE_RPM LOCAL_SPEC OUT.patch` creates a one-line patch only when the local spec VCS exactly matches the frozen manifest; it refuses unknown or already modified specs. A project-wide switch before those exclusions would expose unreviewed public bitcode archives. Angle must be checked against its **current** final link before adding an opt-out: historical evidence showed GCC/gold, but current behavior is UNKNOWN. Source opt-outs must be applied in both candidate and matched LLD-only baseline if they affect either build's non-LTO behavior.

## 4. QB audit tool and test result

`audit_qb_thinlto.py MANIFEST.json OUT.json` consumes per-package actual process traces, toolchain SHA, expected linker process path, bitcode/index/backend samples, ELF pairs, public archives, failure logs and resource JSON. It reports `THIN_BACKEND_CONFIRMED`, `EXPLICIT_OPTOUT`, `NATIVE_ONLY`, `NOT_REBUILT`, `FAILED`, `THIN_REQUEST_UNVERIFIED` or `UNKNOWN`. It does **not** promote CFLAGS text to backend evidence. `build_log_requests()` separates commands from configuration text. It records first build diagnostic, static ABI/safety deltas and distinguishes process-tree RSS sum upper bound from cgroup peak RSS. The QB evidence manifest must map the traced linker path to the hashed binary in its build root; actual source/config/rebuild identity must also be supplied by QB. Missing evidence remains UNKNOWN.

The local self-test manifest contains real Meson enabled/opt-out traces and artifacts, an earlier explicit-fno probe, a log-only UNKNOWN, a resource sample, and *marked synthetic* failure/archive-violation/not-rebuilt cases. Nine of nine expected cases were classified as designed; the synthetic mixed archive correctly blocked promotion even though backend was confirmed. `test_local.py` passed six regression tests, including missing/wrong linker path and source-VCS mismatch fail-closed checks; output is `TEST_RESULTS.log`. These are **not** QB coverage or ABI product results.

## Remaining work before experiment QB

1. QB config owner selects/reviews a non-master route for `config-draft/base-support.patch` and `config-draft/unified-experiment.patch`, confirms inheritance and effective ARMv7l macros, and supplies actual config commit/hash.
2. Source owners materialize/review all opt-outs in `OPT_OUT_CONFIG.csv` for the chosen rebuild set, or prove an equivalent package-scoped QB mechanism; certify public archives stay native. Resolve angle's current link identity.
3. Freeze source/dependency/rebuild inputs against an LLD-only baseline. Collect actual worker Clang/LLD hashes, final argv/response files, bitcode and backend evidence, archive formats, ABI/security and resource measurements. Stop on wrong linker, unintended public bitcode, or unexplained ABI/build regression.
4. Keep LWE and libphonenumber native until matched consumer/functional ABI closure; strict ABI differences from the earlier A/B remain unresolved. No recommendation for global ThinLTO activation follows from this local precheck.
