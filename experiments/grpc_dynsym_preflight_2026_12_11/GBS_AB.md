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

### G-1 Baseline dependency resolution

The unmodified public SRPM inputs were staged in a fresh copy of the same
GStreamer user-namespace/Bubblewrap GBS entry. Source tar SHA-256:
`db1bb7207b088a10bf343407bd570d40b10d029b36d5a7a477298c53733ba740`;
unmodified spec SHA-256:
`55aa3ab22c9f4297acf65eae55fbca6f8eea5ab9252a98ceab0ab68e83f02f9c`.
The build requested `armv7l`, the saved `tizen_unified_standard` profile,
`--threads=1`, `_smp_mflags -j1`, and `__make /usr/bin/make -j1 VERBOSE=1`.
Administrator authentication used the normal isolated entry; no password
was logged or saved.

GBS 2.1.1 resolved **zero** packages and exited with code **1** before a
compiler or linker ran. Its dependency resolver reported the following eight
missing providers ([machine-readable list](gbs-missing-providers.csv)):

| Required provider | Resolution |
|---|---|
| `python-cython` | missing |
| `pkgconfig(protobuf)` | missing |
| `pkgconfig(re2)` | missing |
| `pkgconfig(libsystemd)` | missing |
| `protobuf-devel` | missing |
| `protobuf-lite-devel` | missing |
| `protobuf-lite-static` | missing |
| `protobuf-static` | missing |

The complete raw log and execve trace remain in the local scratch area;
their SHA-256 values are respectively
`cafb2a0a1c3f25e51f125b9cb10454ddd867830ff9557f43f962a918184a15cc`
and `b7e801a6e23aa071c62730b728d13062517b5305005630e2009dcfa2e84c4532`.
The resolver took 6.29 seconds and peaked at 62,820 KiB host RSS. There is
no Baseline ELF or RPM from this attempt, so the 23-ELF export comparison is
**NOT_TESTED**. Candidate is **BLOCKED**: the static gate passing does not
override a missing Baseline or the A/B dependency identity requirement. No
Candidate source or spec modification was applied, and no QEMU run occurred.

### Gate interpretation and minimum unblock

D-1 explicitly removes the earlier exact-image-source and preverified
158-dependency requirements. It also explicitly says to use the saved GBS
repositories and classify unresolved dependencies as **BLOCKED**. Therefore
the eight missing providers are an environment block, not a compiler or
linker FAIL. The minimum unblock is an authorized matching RPM repository or
local RPM cache supplying these eight providers for the frozen Base/Unified
setup. Once GBS resolves them, build the original Baseline first, compare its
23 exports with the image, then recheck the whitelist/size gate against the
new Baseline before any Candidate build. Do not substitute a different
snapshot without recording and approving its dependency identity.

| Deliverable | Status |
|---|---|
| D-2 whitelist and D-4 static estimate | **PASS**, E2 model |
| G-1 Baseline RPM | **BLOCKED**, dependency resolution |
| Image-vs-Baseline export delta | **NOT_TESTED** |
| G-2 Candidate release and build | **BLOCKED** by G-1 |
| Single-variable argv, dependency NEVR, ELF/RPM size | **NOT_TESTED** |
| ABI, consumer resolution, helloworld link/QEMU | **NOT_TESTED** |
