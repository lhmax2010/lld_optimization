# Unified ARMv7l ThinLTO QuickBuild implementation handoff

Status: **draft, do not launch**. This is a configuration handoff, not a QuickBuild result.

**2026-12-07 completion update:** `completion/REPORT.md` closes the current angle source/link selection and audits the existing LLVM archive converter. Current `scm/meta/qb` master is `43b4d165fc0cbe62eeaee0a424cfe8ca7369506e`; Base/Unified `project_config` hashes remain identical to the pinned `eee2734` versions. No documented or locally validated prjconf mechanism applies `_lto_disable` from `OPT_OUT_CONFIG.csv` per source package. A global `_lto_disable 0` disables the existing macro path for every package. Use pinned spec patches for the selected rebuild set; four are ready in `completion/patches/`. Do not start the project-wide switch before the rest of the selected opt-outs are effective.

**2026-12-07 local admission update:** `local_admission/REPORT.md` contains the real Meson libdrm probe, current Base/Unified public archive inventory, source-pinned `OPT_OUT_CONFIG.csv`, three current-source spec opt-out patches, and a QB evidence classifier with passing local tests. `LOCAL_READINESS=BLOCKED` because remaining public archive/source opt-outs have not been materialized. `QB_READINESS=BLOCKED` until the configuration owner confirms the QB route and selected rebuild set passes these gates.

For a selected unpatched source RPM, run `python3 local_admission/stage_optout.py SOURCE_RPM LOCAL_SPEC OUT.patch`; it verifies the exact VCS from `OPT_OUT_CONFIG.csv` and writes a one-line spec patch. Apply and review it in the source owner's workflow. This generator does not download specs or change upstream repositories.

## Change units

1. Apply `config-draft/base-support.patch` to pinned `scm/meta/qb` master in a review branch. It is default off and changes only the Clang macro path. The GCC macro stays native. It exports `NM=llvm-nm` only during active Clang ThinLTO `%build`/`%install` expansion.
2. Apply `config-draft/unified-experiment.patch` only to the experimental Unified ARMv7l project configuration. It defines `_with_thinlto 1` inside `%ifarch armv7l`; other architectures and Base remain off. Remove this small hunk to roll back project opt-in.
3. In packages that cannot yet participate, define `%_lto_disable 1` in their spec or scoped build metadata before build flags expand. Preserve later explicit `-fno-lto`. Do not remove LWE's existing `-fno-lto`.

The pinned patches pass `git apply --check`, and the local 16-case RPM expansion matrix passes. The actual OBS/QB project configuration parser and branch selection are not yet exercised. The current Unified config says `derived from Tizen:Base`; a prior GBS root contains both macro sets, but current QB inheritance ordering and branch override require the build owner's confirmation.

## Initial opt-out

| Scope | Initial action | Reason |
|---|---|---|
| lightweight-web-engine, both common and TV profiles | Native / explicit opt-out | Existing final `-fno-lto`, strict ABI FAIL, LWE 1.5.11 versus image 1.6.0 mismatch, and weak OBJECT exception |
| libphonenumber, including geocoding | Native / explicit opt-out | 332 weak exports changed in prior A/B; consumer closure incomplete |
| Any package delivering public `.a` or relocatable `.o` | Native until archive contract verified | GNU `nm` and `strip` reported unrecognized bitcode despite exit status 0; current cache shows examples including protobuf-devel, ncurses-devel, lua-devel, glibc-devel, libstdc++-devel |
| glibc, dynamic loader, toolchain runtimes and bootstrap/partial-link targets if rebuilt | Native pending dedicated owner validation | Loader/bootstrap and mixed-toolchain risk; no proof from small probes |
| Any package using non-LLD final link or an incompatible direct-link path | Native pending investigation | ThinLTO bitcode must reach an actual compatible linker/backend |

This is a policy list, not a claim that all named packages are in the future rebuild set. The current Base/Unified repository filelists have been inventoried in `local_admission/archive-audit/`. `completion/OPT_OUT_CONFIG.reviewed.csv` records 56 current Unified ARMv7l source rows. Four pinned source-spec patches, including angle, are ready under `completion/patches/`; 52 other source rows are not staged. Angle's current GN build is GCC/gold selected, but the gold executable SHA is unavailable without a process trace. Freeze the actual QB rebuild set before deciding which of the 52 need patches.

## Preconditions to experimental QuickBuild

- Confirm a non-master `scm/meta/qb` branch or project-config override can be selected by QB and retain its input commit; **do not modify master directly**.
- Confirm Unified ARMv7l inherits the intended Base macro revision and Tizen Clang/LLD 22.1.8; record binary paths and SHA-256 from the actual worker.
- Materialize initial package opt-outs before activation. For public static/devel archives, enforce a post-build member-format check; reject exposed bitcode until consumers are certified with `llvm-ar`/`llvm-nm` and a documented toolchain contract.
- Do not invoke `llvm-static-archives-native.py` for ARMv7l: the current LLVM package limits it to x86_64 and its policy does not certify Thumb-2, softfp, ARM REL or EHABI. Keep public archive producers native by opt-out until a separate, reviewed ARM policy exists.
- Meson environment flag propagation and macro-derived package opt-out passed a bounded libdrm build in the existing controlled ARMv7l root. Revalidate the actual package spec and build command for each QB target; the local probe was not an RPM build.
- Fix one experiment snapshot/rebuild list with the same source, dependency, Accelerator, macros and other optimization switches for candidate and LLD-only baseline. Exclude RELR, Safe ICF and Orderfile changes.
- Define resource budget; `--thinlto-jobs=1` controls per-link backend concurrency but does not cap parallel packages or total memory. Keep worker and package concurrency bounded.

## Build result analysis

For every rebuilt package and final link, retain source commit/SRPM hash, dependency NEVR/content identity, project-config commit, compiler/linker argv and rsp, toolchain binary hashes, bitcode/native object inventory, ThinLTO index/backend evidence, CPU/wall time and cgroup peak RSS where available. Classify each final target as `THIN_BACKEND_CONFIRMED`, `NATIVE_ONLY`, `EXPLICIT_OPTOUT`, `THIN_REQUEST_UNVERIFIED`, `FAILED`, `NOT_REBUILT` or `UNKNOWN`; keep these separate from package counts. Stop on wrong linker identity, unintended LTO in GCC or excluded packages, unexpected public bitcode archive, unresolved ABI change, or reproducible compiler/linker failure. Compare only matching artifacts, including symbols/versions, SONAME, DT_NEEDED, EHABI, security properties, ELF/RPM size and build resources. QB success does not by itself approve product default enablement.

Run `python3 local_admission/audit_qb_thinlto.py MANIFEST.json OUT.json` with one evidence record per target. `local_admission/qb-audit/selftest-manifest.json` demonstrates the schema and `local_admission/qb-audit/selftest-result.json` records expected classifications. A compiler option in a build log is only a request; backend confirmation requires matching LLD binary SHA and expected `execve` linker path in the same build root, actual compile/link argv, bitcode input, ThinLTO index and native backend objects. For public archives, include every delivered `.a`/`.o` in the per-package manifest and reject bitcode/mixed member formats until the downstream contract is reviewed. Report absent packages as `UNKNOWN` or `NOT_REBUILT`, never as optimized.
