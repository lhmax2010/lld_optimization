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

## Second round under PM decision D-1 to D-5

The preceding BLOCKED decision remains the record of the original G-0/G-2
rules. The later PM decision authorizes the public `grpc-1.76.0-0.src.rpm`
from Unified `20261203.225642` as the common A/B source and allows GBS to
resolve dependencies from saved Base `20261203.022926` and Unified Toolchain
`20261203.094314` repositories. This is a research package A/B; it does not
establish identity with the published image build.

### D-2 whitelist and D-4 estimate (before GBS)

The [generator](pm_allowlist.py) reuses the frozen 23-ELF census and all 1,049
modeled binding rows. It demangles exported names and retains the PM's C
prefixes, `grpc::` and `grpc_event_engine::` namespaces, and their named C++
metadata and thunks. It unions those with **all** names in the binding rows.
The output is an [exact-name whitelist](pm-allowlist.txt), [anonymous version
script](pm-allowlist.map), [per-ELF estimate](pm-estimate.csv), and [hidden
name list](pm-hidden.txt). The script is a link input; the RPM spec remains
untouched until the Candidate build.

| Static property | Result |
|---|---:|
| Public-rule unique names | 5,694 |
| Unique names in 1,049 binding rows | 468 |
| Union whitelist | 5,808 |
| Unique names slated for hiding | 23,795 |
| Hidden export **entries** across 23 ELF | 46,467 |
| `.dynsym` proxy (16 B per hidden entry) | 743,472 B |
| `.gnu.hash` chain proxy (4 B per hidden entry) | 185,868 B |
| **Combined D-4 proxy** | **929,340 B** |

The estimate exceeds the **200 KB** D-4 gate. It is neither a measured ELF
change nor a lower bound: hash layout, strings, section alignment and a
different A/B source snapshot can change the result. A bounded recheck of the
23 package ELF and 14 same-name possible consumers found **0** lookup-import
or hidden-name-literal rows ([CSV](pm-lookup-risks.csv)); this means **not
found in the checked scope**, not an assertion about every SDK/plugin user.
The 13 non-direct same-name consumers remain outside this binding model;
their identities and reasons are retained in [possible-consumers.csv](possible-consumers.csv).
The 99 colliding abseil/protobuf names may change external interposition
behavior when gRPC copies are localized; PM accepted this research-stage
boundary, while SDK/product ABI remains owner review work.

**Stage result: PASS for the revised static Candidate size/lookup gate, E2
model.** Baseline GBS and its source-dependent export comparison follow.
