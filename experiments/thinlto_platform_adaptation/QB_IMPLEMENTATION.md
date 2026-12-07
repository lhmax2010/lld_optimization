# Unified ARMv7l ThinLTO QuickBuild implementation handoff

Status: **draft, do not launch**. This is a configuration handoff, not a QuickBuild result.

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

This is a policy list, not a claim that all named packages are in the future rebuild set. The eight archive-producing RPM names observed in the bounded 480-RPM LWE cache are in `compat-precheck/archive-package-candidates.csv`; a full target repository manifest is still needed before enumerating exact opt-out specs.

## Preconditions to experimental QuickBuild

- Confirm a non-master `scm/meta/qb` branch or project-config override can be selected by QB and retain its input commit; **do not modify master directly**.
- Confirm Unified ARMv7l inherits the intended Base macro revision and Tizen Clang/LLD 22.1.8; record binary paths and SHA-256 from the actual worker.
- Materialize initial package opt-outs before activation. For public static/devel archives, enforce a post-build member-format check; reject exposed bitcode until consumers are certified with `llvm-ar`/`llvm-nm` and a documented toolchain contract.
- Resolve Meson package propagation in a controlled build root and prove `-fno-lto` precedence for packages whose build systems append it.
- Fix one experiment snapshot/rebuild list with the same source, dependency, Accelerator, macros and other optimization switches for candidate and LLD-only baseline. Exclude RELR, Safe ICF and Orderfile changes.
- Define resource budget; `--thinlto-jobs=1` controls per-link backend concurrency but does not cap parallel packages or total memory. Keep worker and package concurrency bounded.

## Build result analysis

For every rebuilt package and final link, retain source commit/SRPM hash, dependency NEVR/content identity, project-config commit, compiler/linker argv and rsp, toolchain binary hashes, bitcode/native object inventory, ThinLTO index/backend evidence, CPU/wall time and cgroup peak RSS where available. Classify each final target as `LLD_CONFIRMED`, `BITCODE_PRESENT`, `THIN_BACKEND_CONFIRMED`, `NATIVE_ONLY`, `EXPLICIT_OPTOUT`, `FAILED`, `NOT_REBUILT` or `UNKNOWN`; keep these separate from package counts. Stop on wrong linker identity, unintended LTO in GCC or excluded packages, unexpected public bitcode archive, unresolved ABI change, or reproducible compiler/linker failure. Compare only matching artifacts, including symbols/versions, SONAME, DT_NEEDED, EHABI, security properties, ELF/RPM size and build resources. QB success does not by itself approve product default enablement.
