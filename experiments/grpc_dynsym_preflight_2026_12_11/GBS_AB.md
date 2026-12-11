# gRPC GBS A/B status

**GBS phase: BLOCKED at G-0. Baseline: NOT_STARTED. Candidate: NOT_STARTED.** No GBS invocation, administrator authentication, RPM build, relink or QEMU smoke was performed in this phase.

| Item | Baseline | Candidate |
|---|---|---|
| Source/spec | Exact Unified Toolchain snapshot SRPM/spec missing locally | Must use the same exact source once obtained |
| Dependencies | Saved gRPC log lists 158, but matched 158/158 NEVR and content identity not established | Must equal Baseline 158/158 |
| Compiler/linker argv | NOT_TESTED | NOT_TESTED |
| ELF section, PT_LOAD and file byte delta | NOT_TESTED | NOT_TESTED |
| Runtime/debuginfo RPM compressed byte delta | NOT_TESTED | NOT_TESTED |
| ABI, exports, SONAME, ordered NEEDED, symbol versions | NOT_TESTED | NOT_TESTED |
| Consumer resolution | Static model only | NOT_TESTED |
| QEMU functional smoke | NOT_TESTED | NOT_TESTED |

The host resource gate passes (182 GiB free NVMe, 17.94 GiB MemAvailable); source/dependency identity blocks G-1. G-2 also independently blocks Candidate because the provisional whitelist is not proven to cover all public C++/SDK exports and possible consumers, and final target-link scope is unknown. The [preflight report](REPORT.md) gives the conditional **static** estimate and the minimum evidence needed for PM reconsideration. No measured ELF/RPM delta or runtime result exists.
