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

## D-6 dependency unblock attempt

**D-6: BLOCKED at snapshot availability. No new RPM was downloaded or added,
and no GBS process was started in this round.** The saved GStreamer build
environment was not modified. The D-2 whitelist of 5,808 names and its
929,340 B `.dynsym + .gnu.hash` proxy remain the frozen research inputs;
neither number is an observed candidate gain.

The exact Base Toolchain `20261203.022926` public package repository and its
`repomd.xml` are accessible. Its verified primary metadata (SHA-256
`90443aa7a5ef4901a3f004b8adcbac2055f8a5183bfe82c247afd8993054e992`)
contains **none** of the eight missing provider names. The paired original
Unified Toolchain `20261203.094314` public repository returns HTTP **404** at
both its saved RBS location and the corresponding snapshots location. Thus
neither the D-6 “download into a local repository” option nor the “use both
remote repositories” option can complete the original pair.

The D-6 fallback Unified `20261203.225642` exists. Its primary metadata
(SHA-256
`bd1fe7f2bf0edf924eda2bae0d18e73af15b2897936fbfc3e63ac93fbd528938`)
indexes ARMv7l packages for **all eight** providers; these are index records,
**not downloaded RPMs**. However, [its official build.xml](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified/tizen-unified_20261203.225642/build.xml)
identifies the corresponding Base as `tizen-base_20261130.045135`, whose
public snapshot directory and `repomd.xml` currently return HTTP **404**.
[Snapshot checks](d6-snapshot-availability.csv) and [provider index](d6-provider-index.csv)
retain the bounded observations. A different available Base Toolchain
snapshot is not this declared Base, so substituting it would change the
approved build environment.

### D-6 gate interpretation and resumption condition

The instruction permits changing to the later Unified snapshot only **with
its corresponding Base snapshot**. The identity is taken from that Unified
snapshot's own `build.xml`, rather than inferred from timestamps. Because
that Base is unavailable publicly and no exact local cache has been
identified, dependency completion is **BLOCKED**, not a compiler/linker
FAIL. No package has a newly recorded RPM SHA-256 because no package was
downloaded. To resume, supply the exact Base `tizen-base_20261130.045135`
repository/cache, or restore the original Unified Toolchain
`20261203.094314` package repository. Then use a new gRPC-only build root,
record all newly fetched package NEVR/URL/SHA-256 and transitive closure,
and start again with the unchanged Baseline spec. The 23-ELF export delta,
Candidate build, argv/NEVR/size/ABI/consumer checks and QEMU helloworld
remain **NOT_TESTED**.

Evidence commands (read-only HTTP GET; response bodies discarded for 404
tests):

```text
curl -L -sS -o /dev/null -w '%{http_code}\n' <snapshot-package-URL>
curl -LfsS <fallback-Unified-build.xml>  # read base_id
curl -LfsS <public-repomd.xml>           # read primary location/checksum
sha256sum <locally-saved-primary.xml.gz> # compare repomd checksum
```

## D-7 current public snapshot pair

D-7 supersedes D-6's snapshot requirement. The public Unified `latest`
`build.xml` resolves to `tizen-unified_20261210.120633`; the snapshot's own
`build.xml` names `tizen-base_20261205.142324` as its Base. Both matching
binary repositories return HTTP 200 for `repodata/repomd.xml`. The selected
pair, build metadata SHA-256 and source identity are frozen in
[d7-inputs.csv](d7-inputs.csv). No third snapshot is configured for this A/B.

The selected Unified source repository contains
`grpc-1.76.0-0.src.rpm`, SHA-256
`3c409c07534ed8006c4bad8324711e3c01ca82077cf5809f6db8d409401474ed`.
That SHA matches the already inspected public SRPM, so the **5,808-name D-2
whitelist is retained**. Its RPM header reports source architecture
`aarch64`; the identical, architecture-independent SRPM payload is used to
request an `armv7l` GBS build. This is not evidence that the resulting
binary will use Clang/LLD; actual compiler/linker argv remains a hard gate.
The new build root and repository cache are separate from GStreamer. At
selection time NVMe had 161 GiB free and MemAvailable was about 16.7 GiB.

**Snapshot/source selection: PASS.** Baseline build and package-identity
collection are next. The earlier D-6 BLOCKED result remains historical.

### D-7 GBS start and authentication gate

An independent gRPC-only GBS root and cache were prepared from the selected
pair. The original SRPM spec and tarball SHA-256 match the frozen source
records above. A matching-Base `qemu-linux-user-cross` RPM was downloaded
only to stage the binfmt registration text in the private namespace; its
NEVR, URL and SHA are in [d7-inputs.csv](d7-inputs.csv). The private
namespace was **not** entered and the helper was **not** activated because
authentication did not complete.

The public buildlog for this snapshot identifies its original C and C++
compiler as GNU 14.2.0 (local raw log SHA-256
`c67b1e53f70f50b1c03cdcadd4a7f5ab5a1f9a13d9a47d8fe421c9fdb8e3ea07`).
The new gRPC-only entry was prepared with the existing
`_toolchain_override clang` GBS macro so both future variants would request
Clang without touching the SRPM, global configuration or isolation mode.
The selected Base metadata lists Clang 22.1.8-9.4, but **no compiler or
linker actually ran**, so their executable paths, versions and SHA-256 are
**NOT_TESTED**. GNU versus LLD must still be decided from the future
`execve` trace, not from package presence or this public buildlog.

The first normal sudo terminal reported one incorrect password attempt; an
allowed retry reported that a password was required. Both were stopped
before GBS started. No password was saved or logged. Local raw authentication
logs have SHA-256
`1030f7eb62932c3e94ae5dca7a3f0a75bea71668452dae44eff02941653db499`
and `9b3a3b7a78f239c4473bb193476b1a860c91f1c2b4fab9c7639eceea414a60fb`.
The GBS build log has no dependency-resolution, compiler, linker or RPM
events. The pending sudo/build process tree was terminated and checked
absent.

| D-7 stage | Status |
|---|---|
| Current matched public snapshot pair | **PASS** |
| Same-snapshot gRPC SRPM, version 1.76.0 | **PASS** |
| 5,808-name whitelist reuse | **PASS** as a prepared input |
| Separate gRPC build root/cache | **PASS** as preparation |
| Baseline GBS | **BLOCKED** at administrator authentication |
| Actual Clang/LLD identity and installed-package NEVR/URL/SHA manifest | **NOT_TESTED** |
| Baseline-vs-image 23-ELF export delta | **NOT_TESTED** |
| Candidate, section/ELF/RPM A/B, ABI and consumer checks | **NOT_TESTED** |
| helloworld linkage and isolated QEMU | **NOT_TESTED** |

Resume from the unchanged Baseline entry when normal authentication is
available. The pair and source are frozen; no alternate repository or
package mix is needed. The numeric D-4 projection remains a static model,
not a measured size or memory result.
