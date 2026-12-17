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

## D-8 Baseline retry: actual toolchain gate

The normal authentication succeeded. The first fresh-root attempt resolved
the package dependencies but stopped at 0 seconds because GBS expected the
SRPM's six files in its local source directory, which the fresh root had not
populated. No compiler or linker ran in that attempt. This was treated as
the one allowed **environment** repair: a new gRPC-only root was prepared
with those six **byte-identical** original SRPM files. The spec SHA-256
remained `55aa3ab22c9f4297acf65eae55fbca6f8eea5ab9252a98ceab0ab68e83f02f9c`;
the source tar SHA-256 remained
`db1bb7207b088a10bf343407bd570d40b10d029b36d5a7a477298c53733ba740`.
The first attempt's local raw log SHA-256 is
`20b2f18d8963ebec9a18308906e37defbfc1375a92130c8ab7c6807ba7ccc823`.
The selected Base/Unified pair, `--threads=1`, `-j1`, isolation and
`_toolchain_override clang` request were unchanged.

The environment retry installed **153** build-root RPMs, **136** from the
selected Base and **17** from the selected Unified repository. The
[full installed-package manifest](d8-baseline-dependencies.csv) gives each
NEVRA, exact public download URL and downloaded RPM SHA-256. All **153/153**
cached RPM SHA-256 values match their respective official primary repository
metadata. The [manifest generator](record_gbs_packages.py) takes private
paths as arguments and writes no private path to its output. Manifest
SHA-256: `7532afa4f4251b01736f3e802447b00e0eb2df2e1ce894782fcf0435e8537251`.

**The actual compiler/linker gate failed.** CMake identified GNU **14.2.0**
for both C and C++. The `execve` trace shows `/bin/c++` compiling gRPC files
and the GCC `collect2` driver invoking
`/usr/armv7l-tizen-linux-gnueabi/bin/ld` during a CMake link probe. The
installed linker is binutils **2.43**, not LLD. Paths below are paths
*inside the isolated ARM build root*, not host locations:

| Executed tool | Identity | SHA-256 |
|---|---|---|
| `/bin/cc` | GCC 14.2.0 | `d9acc2337e2d3c830178e3b9460067f69937f24d801c10a3ce79530e725b9a0e` |
| `/bin/c++` | GCC 14.2.0 | `2fd1a49303ae6b282712c0fdd9cc8af191877ab321f9cb07b5b73da780e27a5c` |
| `/usr/armv7l-tizen-linux-gnueabi/bin/ld` | GNU binutils 2.43 | `b80046e74868f5b8f8b3f6c22fa8122ae951a32e8672a2075698c6f75087649a` |

The standard snapshot's downloaded project configuration (SHA-256
`94dc8d3e2f4e85f5138ea9fe4124f370af9c6cf68ef5331e42135e691963bc8f`)
requires `gcc`/`gcc-c++` and has no `_toolchain_override` definition.
Although the GBS argv **did** carry `_toolchain_override clang`, the macro
had no effect on its tool selection. This is why a package-index listing
Clang 22.1.8 cannot establish a Clang build.

After observing the actual GNU compiler and linker, we terminated only the
user-owned `make -j1` node of this gRPC process tree. GBS then exited; no
experiment build or stop process remains. The raw build/execve logs remain
local, with SHA-256 respectively
`e0cddad32005d5cf11311544cbadd5513a8224881bc7a6fa5ab685b8729c431a`
and `956c32caf55cfdff6408cd166c81e72001373f4b4aafc540268ff6e566cb0bf0`.
The interrupted attempt took 14:36.83 elapsed with 1,323,456 KiB peak
host RSS. GBS's nonzero exit is the deliberate hard-gate stop, **not** a
source compilation failure. No Baseline RPM was produced.

| D-8 validation | Status |
|---|---|
| Authentication and paired-repository dependency resolution | **PASS** |
| Installed package NEVR/URL/SHA identity | **PASS**, 153/153 |
| Actual Clang + LLD identity | **BLOCKED**; GNU 14.2.0 + GNU ld 2.43 executed |
| Baseline RPM and 23-ELF export comparison | **NOT_TESTED** |
| Candidate and single-variable argv/NEVR/size/ABI checks | **NOT_TESTED** |
| Consumer resolution, helloworld and QEMU | **NOT_TESTED** |

**Stop condition:** D-7 explicitly requires Clang and LLD. A new local
build-configuration mechanism would be needed to select both tools in this
standard snapshot; that mechanism is outside D-8's approved
`_toolchain_override clang` entry. No Candidate build, snapshot switch or
spec workaround was attempted. The 929,340 B size figure remains a static
projection from the earlier image, not a Clang A/B measurement.

## D-9: image toolchain identity gate

**Status: BLOCKED before any D-9 GBS build.** The D-9 branch requires all
23 installed gRPC ELF to be attributable to either Clang + LLD or GCC +
GNU ld. The saved official `libgrpc-1.76.0-0.armv7l.rpm` from Unified
`20261203.094314` has SHA-256
`a262f852ebe336d18c6237862238005aa5b1558f79d49339bcc143e3d25d3139`.
Its 23 regular ELF files match the frozen Baseline 1247737 image inventory
**23/23 by SHA-256**. This makes the RPM a valid read-only carrier for the
image files, without mounting or re-extracting the full image. Per-file
results are in [d9-image-toolchain.csv](d9-image-toolchain.csv), generated by
[check_image_toolchain.py](check_image_toolchain.py). Their SHA-256 values are
`75b02446e30bc0efc87f417493c1a82728a27737f180a099da23ad7945092392`
and `04be904ed88cc6bd99b88ee27180cded0bc51ca7d4bebf40ce15945441c39a75`.

| Read-only identity evidence, all 23 | Result |
|---|---:|
| Exact image/RPM ELF SHA matches | 23/23 |
| `.comment` sections present | 0/23 |
| Embedded `Linker: LLD`, `LLD `, `GCC:`, `clang version` or `GNU ld` marker | 0/23 |
| `.relro_padding` section present | 23/23 |

`.relro_padding` is a layout observation, **not** sufficient proof of which
linker executed. A saved gRPC build log from a *different* Baseline build
reports `Clang 22.1.8` for C and C++ (log SHA-256
`55d3ebf8a81567ea742eb8353a104ce96cb80264e741c467aad4245a41ffe850`),
but it has no final `ld.lld`/GNU ld argv. Its source snapshot is not the
frozen Baseline 1247737 snapshot, so it cannot identify all 23 exact ELF's
final linker. The D-8 public current-snapshot build log explicitly reports
GCC 14.2.0, but it too is a different snapshot and does not identify the
image files. Consequently **compiler: UNKNOWN for these exact 23 ELF;
linker: UNKNOWN**. No all-Clang/LLD or all-GCC/GNU-ld route is established.

The D-9 configuration transplant, local project-config diff and SHA, new
Clang/LLD executable hashes, Baseline RPM, 23-ELF export delta, Candidate,
section/ELF/RPM A/B, ABI, consumer resolution, helloworld and QEMU are all
**NOT_TESTED**. The previously frozen snapshot pair, source SRPM and 5,808
name whitelist remain intact. The D-8 interrupted GCC build is not a
Baseline RPM. No new GBS build, repository change, or configuration edit was
made in D-9.

### D-9 gate interpretation and handoff

D-9 explicitly says a mixed or unidentifiable image toolchain is BLOCKED.
Although Clang is plausible from related logs, neither the missing
`.comment` nor `.relro_padding` proves the required final linker identity.
Choosing either toolchain would change the experiment's provenance before
the branch gate is met. We therefore stop at the read-only identity check.

To resume on an internal build machine under D-7 item 6, supply: (1) an
authenticated build log or final compiler and linker `execve`/argv for the
**same 23 image ELF**, linked to their SHA-256 or exact RPM identity; (2) the
frozen public `grpc-1.76.0-0.src.rpm`, unmodified spec, selected Base/Unified
snapshot metadata and the [5,808-name whitelist](pm-allowlist.map); (3) the
prepared [Candidate spec diff](candidate-spec-draft.diff), updated to the
final anonymous script path without any compile-flag change; (4) the
[inventory and consumer-check scripts](analyze.py) plus a target loader/libc
and QEMU for the stated smoke test. Bring back only a sanitized manifest of
package NEVRA/source hashes, compiler/linker hashes and argv-difference
counts, ELF/RPM section and ABI tables, consumer-resolution counts, test
exit status/output hash and raw-log hashes. Keep internal paths, raw logs,
RPMs and build roots on that machine. After toolchain identity is proven,
the relevant D-9 route can be selected and the same Baseline/Candidate input
conditions enforced.

## D-10 stage 1: matched debuginfo identity

**Linker gate: PASS. Compiler gate: PASS for gRPC source compilation units.**
The official Toolchain Unified `20261209.132643` debug RPM
`libgrpc-debuginfo-1.76.0-0.armv7l.rpm` has SHA-256
`559164a4b5dc1a1819c27661c763880e4705dce55e4446fff5d3a57945fd4440`;
this matches that repository's `primary.xml.gz` checksum entry. Its 23
debug files match the 23 Baseline-image ELF by `.gnu_debuglink` CRC32
**23/23**. Each matched `.comment` says `Linker: LLD 22.1.8`.

DWARF compile-unit producer records from these debug files show **1,690
Clang 22.1.8 gRPC-source CUs and 0 GNU gRPC-source CUs**. Another 55 GNU
producer CUs are outside the gRPC source tree (runtime/startup material);
they are retained in the count rather than interpreted as the gRPC
front end. The per-ELF CRC, linker marker and producer counts are in
[d10-debuglink-producers.csv](d10-debuglink-producers.csv), SHA-256
`48a952b749dbab97a8c072f2c6dffafb0f2174adc57b37b298038dbafe929696`.
The [read-only checker](check_d10_debuginfo.py) has SHA-256
`d8cd00b8bfc8b34f78848e7f31edd21d9865536731ebfeefe043e1c7fd590d37`.
It does not execute image code or publish raw DWARF paths. This directly
resolves D-9's absent stripped-file `.comment` marker; D-9's historical
BLOCKED result remains unchanged.

The Unified Toolchain snapshot's `build.xml` is accessible and has SHA-256
`cc91a5b4edd06666fb9064f24c54356a88ff29b784f351353ca2c2f9be926d7f`.
It names Base Toolchain `20261208.114415`, whose accessible `build.xml`
has SHA-256
`9628dbff1e056792a8a68a3b8e6b17a52b04a982e6eaea7f64315f3b7150a842`.
The same Unified snapshot's `grpc-1.76.0-0.src.rpm` is accessible, with
SHA-256 `6ad4f039de1b26fe43847fe857fd8460ea2b9da83e0e6b22dec9af6536305139`.
Although its NEVR and VCS match the prior SRPM, it is **not byte-identical**
to the earlier `3c409c07…` source RPM; D-10 therefore requires a fresh D-2
whitelist from the new Baseline exports. No new Baseline or Candidate was
built in this stage. The build toolchain still requires actual `execve`
verification.

## D-10 stage 2: exact Baseline and Candidate admission

**Baseline: PASS. Candidate admission: PASS. Candidate build: NOT_TESTED at
this stage.** The isolated Baseline used the unmodified `grpc.spec` (SHA-256
`55aa3ab22c9f4297acf65eae55fbca6f8eea5ab9252a98ceab0ab68e83f02f9c`),
the Unified Toolchain `20261209.132643`/Base Toolchain `20261208.114415`
pair, their unmodified downloaded project configuration (SHA-256
`4f9f17e1e3aa7d97b4018c7925491502882c3c1b767735e7b8bb3df1b9d4d489`),
`--threads=1`, and `-j1`. Both the new SRPM and the old SRPM contain the
same six source/spec files by SHA-256; the enclosing SRPM byte hashes
differ, so the D-10 whitelist regeneration was performed anyway.

GBS exited 0 and wrote five RPMs. The [build summary](d10-baseline-build-summary.json)
records the raw build/execve/resource log hashes, RPM sizes/hashes and
actual tool hashes. The execve reducer counted **1,848 compilation driver
calls, 45 successful LLD invocations including 23 shared links, and zero
GNU ld invocations**. Formal `libgpr.so`/gRPC library link calls used
`/usr/bin/ld.lld`; this is more specific than a CMake configure probe.
The build took **36:37.18** wall time with **2,145,616 KiB** maximum host
RSS. The executed target Clang SHA-256 is
`c70200c0300fc5178f5ba7d15bbee37d38006e103b78d797831e3cd3d005e0bf`,
the host accelerator Clang SHA-256 is
`531ec983e56ab39e4cde8a4aeeb3b22c458f347fb76613796fbc35c75daa4c51`,
and target LLD SHA-256 is
`f31dd87b1262de96c418cb6cbfb1459279312d59afd79c25af454224044b4342`.
All differ from the saved GStreamer `a4503090…`/`16ca0f9b…` tool binaries;
both D-10 tools report version 22.1.8. The full logs and RPMs remain local.
The [dependency manifest](d10-baseline-dependencies.csv), SHA-256
`3b68c2415ead0f1776f39db05be731d296882137c858a45ba808d6891e58d16f`,
records **159/159** installed package NEVRAs, exact public download URLs and
cached RPM SHA-256.

The installed `libgrpc` RPM's 23 ELF have **23/23 exact SHA-256 matches**
against the frozen Baseline image. Consequently the 23 ELF sizes, all
sections, ordered `DT_NEEDED`, SONAME and exported-symbol sets are identical;
the [per-file comparison](d10-image-vs-baseline.csv), SHA-256
`0529fe9d15a6ae4c8c01f31415d6865bbb6b464304b7fab22cc807a6081446f4`,
shows **0 added and 0 removed export entries**. This is a stronger
reproducibility result than D-10 required; the D-8 >1% drift label is not
needed for this Baseline.

The [D-2 regeneration script](regenerate_d10_allowlist.py) used the new
Baseline exports and the frozen 1,049 binding rows. It produced the same
[5,808-name anonymous version map](d10-allowlist.map) as before, with
**0 added and 0 removed names** (map SHA-256
`29d5f8f6006a7407c65bee56194e1a17116144fd78fe69ab86e1da3399c3bfa7`).
Its [D-4 summary](d10-allowlist-summary.json) estimates **743,472 B**
`.dynsym` plus **185,868 B** `.gnu.hash` reduction, **929,340 B** combined;
this is a static table proxy, not an observed ELF or RPM benefit. The
dynamic-lookup risk check has **0 rows** in the bounded 37-ELF scope. It
was safely reused because all 23 new Baseline ELF are byte-identical to the
previously scanned image libraries, the hidden-name set is identical, and
the other 14 consumer ELF are the same frozen image inputs. This is a
bounded **"not found"** result, not proof that dynamic lookup never occurs.
The D-4 200 KB estimate gate and lookup gate therefore both pass. The
Candidate must still satisfy every G-3/D-5 measured ABI and function gate.

## D-10 stage 3: Candidate link failure

**Status: FAIL (link); stop at Candidate build.** The unchanged Baseline and
Candidate used the same Toolchain snapshot pair, source inputs, `--threads=1`,
`-j1`, and **159/159 identical installed dependency NEVRAs**. The Candidate
[spec diff](d10-candidate-spec.diff) adds only the anonymous version map as
`Source4` and appends `-Wl,--version-script=%{SOURCE4}` plus
`-Wl,--undefined-version` to `LDFLAGS`. The map is the D-2 regenerated
5,808-name file from stage 2. This is the approved one-variable link change;
no C/C++ source or compile flags were intentionally changed.

GBS exited **1**; no Candidate RPM was produced. The first LLD error occurred
while linking `grpc_cpp_plugin`, immediately after linking
`libgrpc_plugin_support.so`. LLD reported **25 distinct undefined symbols**,
including `grpc_cpp_generator::GetHeaderPrologue`. The representative
symbol is a `GLOBAL DEFAULT` dynamic export in the Baseline
`libgrpc_plugin_support.so.1.76.0`, absent from the Candidate dynamic symbol
table, and absent from the 5,808-name map. The version map therefore
removed a build-time dependency that D-2's image-consumer whitelist did not
cover. This is a direct failure of the proposed global version-script scope;
it is not an environment or dependency-resolution error. The build was not
retried and no alternate link parameters were tried.

The [reduced build summary](d10-candidate-build-summary.json) records the raw
build and execve log hashes, actual tool hashes, and **43** successful LLD
execve events (including **21** shared links), with **0 GNU ld**. Clang and
LLD hashes match the Baseline exactly. The
[failure summary](d10-candidate-failure-summary.json) lists the 25 names and
first diagnostic location. The
[partial argv audit](d10-candidate-partial-argv-summary.json) saw **1,834**
Candidate compile invocations and **21** successful link invocations carrying
each of the two new flags. Four Candidate compile argv and seven normalized
link argv were not identical to an original Baseline invocation, so the
full G-3 single-variable argv gate is **not proven**. These may include
configure-stage commands, but their cause was not established. The build
failure itself already mandates stopping under G-3. The private complete
logs, trace, build root, and partial ELF remain local; only reducers, hashes
and summaries are published.

| Check | D-10 result |
|---|---|
| Baseline build and image SHA comparison | PASS; 23/23 exact |
| Candidate build | FAIL; `grpc_cpp_plugin` undefined symbols |
| Candidate ELF/RPM size change | NOT_TESTED; no RPM |
| G-3 ABI, dependency order, security and consumer resolution | NOT_TESTED |
| D-5 helloworld link and QEMU loopback | NOT_TESTED |

**Gate interpretation.** G-3 says a compile or link failure is FAIL and must
stop without changing other parameters. Accordingly, missing plugin-support
exports are recorded as a mechanism defect in this Candidate, not treated as
an environment error eligible for a retry. A future PM-approved iteration
would need to include build-time plugin support consumers in the retained
symbol contract or narrow the version-script scope, then restart a fresh
Baseline/Candidate audit. This is a recommendation only; it was not executed.

**Suggested matrix/report update:** record the gRPC visibility Candidate as
link FAIL, with no measured size or runtime benefit. Preserve the exact
Baseline reproducibility and 929,340-byte static estimate as separate
evidence; the latter is not an observed saving.

## D-11 stage 1: package-build consumer closure

**Preflight: PASS; Candidate build: NOT_TESTED at this stage.** D-10's
byte-identical Baseline, source, Toolchain snapshot pair and 159-package
dependency set were reused without rebuilding. The saved Baseline `ld.lld`
execve trace contains 45 link invocations. Thirty final ELF files remain in
the isolated build tree. Fifteen deleted CMake/driver probe outputs have no
package DSO or archive reference in their saved link argv, so their package
provider use is zero under this bounded model. Separately, the 14 non-package
image consumers were extracted by a userspace ext4 reader from the saved
Baseline rootfs (SHA-256
`5fd26cb6344603ad62b297c86cf3f1b31b45ee51373d1d31c3b5a86ec09517c6`);
all 14 match the frozen ELF inventory SHA. No mount or image modification was
used.

The [D-11 generator and preflight](d11_allowlist_preflight.py) adds **366
unique names** to D-2's 5,808, yielding a [6,174-name map](d11-allowlist.map)
(SHA-256 `bce401273ccecbabcf208286b660b7b8e2db8a5be7d47653d26e8a3b6893cba4`).
All 366 additions are dynamic exports from the one package-built DSO absent
from the image's 23 gRPC ELF, `libgrpc_plugin_support.so.1.76.0`. The 45-link
scan found **25** package-provided imports not already in D-2; all 25 overlap
those 366 names, leaving **0 names unique to rule (b)**. D-2's names and
binding rules remain in the map. The [new-name list](d11-added-names.txt) and
[source/estimate summary](d11-summary.json) preserve those counts.

The [one-shot resolution table](d11-preflight.csv) has **82/82 PASS** rows:
45 Baseline link invocations plus 37 image ELF. For existing link outputs,
every undefined dynamic name also exported by a package DSO is retained; for
the 15 deleted probes, the link argv contain no package DSO/archive input.
For image ELF, the frozen 1,049-row breadth-first `DT_NEEDED` binding model
was checked against the actual undefined-symbol tables; private older gRPC
copies with only same-name collisions are not treated as consumers of the
current package. This is a static resolution model, not a target loader run.

The [D-4 section proxy](d11-estimate.csv) is **739,264 B** `.dynsym` plus
**184,816 B** `.gnu.hash`, **924,080 B** total, still above the 200,000 B
admission threshold. The new hidden set is a subset of D-10's and the same
37 ELF and 23 package ELF were used, so D-10's bounded 0-row dynamic-name
lookup finding remains applicable. It does not establish global absence of
`dlsym` risk. These are estimates, not measured Candidate savings.

## D-11 stage 2: one Candidate build and static ELF comparison

**Build: PASS. ABI: FAIL. Promotion checks: stopped on ABI difference.** The
first isolation attempt was an environment failure because the copied D-10
entry lacked the saved binfmt registration script. The summary and log were
retained locally; the missing file was restored from the same D-10 root and
the one permitted environment retry then completed. No experimental
parameter changed. The D-11 GBS build exited **0** and produced five RPMs.
Its [reduced summary](d11-candidate-build-summary.json) reports 1,848 compile
driver calls, 45 successful LLD calls (23 shared links), 0 GNU ld calls, and
the same Clang/LLD binary hashes as D-10 Baseline. Installed dependency
NEVRAs are **159/159 equal**.

The [23-ELF comparison](d11-elf-ab.csv) reports Candidate total ELF bytes
**13,742,824**, down **10,458,796 B** from Baseline **24,201,620 B**. Removed
dynamic export entries total **46,198**, with none added. Major ELF reductions
include `libgrpc.so` −4,800,052 B, `libgrpc_unsecure.so` −3,484,732 B and
`libgrpc_authorization_provider.so` −1,867,096 B. These are measured
ELF file deltas from the packaged runtime RPM; they do not imply equal installed image or memory
benefit. RPM size comparison and section-level package accounting were not
completed before the ABI gate failure.

The hard ABI gate **fails**: `libgrpc_authorization_provider.so.1.76.0` changed
its ordered `DT_NEEDED` sequence (the other 22 retained sequence). All 23
libraries retained their Baseline SONAMEs; symbol version sections and
security-property comparison were not completed. The version map also changed the dependency set. Stage 3 identifies the
removed entries and measures the other ABI checks.

Per G-3, the ABI discrepancy blocks promotion. Full package and image symbol
resolution proof, Candidate RPM/Provides/Requires accounting, Candidate
`protoc`/`grpc_cpp_plugin` hello-world link and QEMU loopback were not run
after this gate failed. This is **not a passing A/B optimization**, even
though it produced a large ELF delta. Do not infer performance, PSS or product
safety from file-size reduction.

| Check | Result |
|---|---|
| D-11 map preflight | PASS, 82/82; 366 added names; 924,080 B static proxy |
| Candidate build | PASS, 5 RPMs |
| Compile/link tool identity | PASS, Clang/LLD hashes match D-10; GNU ld 0 |
| Dependency NEVRA | PASS, 159/159 |
| ELF file total | −10,458,796 B; Candidate 13,742,824 B |
| Export entries | −46,198; 0 added |
| SONAME | PASS, all 23 unchanged |
| Ordered DT_NEEDED | FAIL, 1/23 changed |
| Other ABI/security, exhaustive resolution, hello-world/QEMU | NOT_TESTED |

The isolated D-11 Candidate root, RPMs, full logs and execve trace remain
local. The report, ELF CSV, D-11 map, scripts and hash summaries are the
published evidence. A new Candidate or revised whitelist requires a new PM
task; no further link experiment was attempted.

## D-11 stage 3: complete checks on the existing Candidate

G-3 stops the build sequence on compilation or link failure. Both RPM builds
completed. The earlier ABI failure blocks promotion, and the remaining
measurements below use the existing RPMs and build roots.

### Link scope and attribution

- All 1,848 compile argv match after normalizing four CMake probe invocations
  with generated temporary identifiers. There are 45 LLD execve records per
  side. The 44 direct records per side match after dropping the approved two
  flags and normalizing the same temporary identifiers. The remaining record
  per side refers to a temporary response file. The original response files
  were unavailable, so their byte identity is unverified.
- All 31 saved CMake link commands match once the two map flags are removed.
  Flags occur on 24 DSO targets in those commands. They appear directly in
  23 LLD execve records. Seven plugin executables carry neither flag and keep
  their dynamic export and dependency lists. The
  [argv scope table](d11-argv-targets.csv) and
  [executable checks](d11-plugin-executables.csv) identify the targets.
  RPM database identities match for 159/159 dependencies.

### Measured size

These are the 23 packaged runtime ELF files and compressed RPMs. The
[D-4 proxy](d11-estimate.csv) estimated 924,080 B for the two symbol tables.
Their measured combined reduction is 1,083,396 B, a difference of 159,316 B
from the proxy. The remaining ELF change includes strings, code, read-only
data, relocations, and alignment. See the [full totals](d11-verification.json)
and [individual RPMs](d11-rpm-ab.csv).

| Metric | Baseline B | Candidate B | Delta B |
|---|---:|---:|---:|
| Runtime ELF files | 24,201,620 | 13,742,824 | −10,458,796 |
| PT_LOAD file bytes | 24,168,452 | 13,709,652 | −10,458,800 |
| .text | 7,671,920 | 6,922,900 | −749,020 |
| .rodata | 3,974,314 | 3,480,839 | −493,475 |
| .data.rel.ro | 185,044 | 163,984 | −21,060 |
| .dynsym | 950,160 | 209,216 | −740,944 |
| .dynstr | 8,036,030 | 917,595 | −7,118,435 |
| .gnu.hash | 411,268 | 68,816 | −342,452 |
| .gnu.version | 118,760 | 26,142 | −92,618 |
| .gnu.version_r | 4,240 | 4,176 | −64 |
| .gnu.version_d | 0 | 0 | 0 |
| .rel.dyn | 406,600 | 364,960 | −41,640 |
| Runtime RPM | 5,158,004 | 3,299,580 | −1,858,424 |
| Both debuginfo RPMs | 71,797,592 | 71,347,532 | −450,060 |
| All five RPMs | 79,946,572 | 77,637,976 | −2,308,596 |

### ABI, consumer resolution, and QEMU

- **ABI FAIL.** All 9,771 allowlisted export entries in the 23 runtime
  libraries are retained with the same name, type, binding and visibility.
  SONAME and checked hardening flags match 23/23. Version requirements
  differ in four libraries. The
  [dependency diff](d11-needed-difference.json) shows that
  `libgrpc_authorization_provider.so.1.76.0` dropped
  `libupb_reflection_lib.so.51`, `libupb_textformat_lib.so.51`, and
  `libz.so.1`. The relative order of the remaining dependencies is unchanged.
  RPM Provides match 5/5. Requires match 4/5, with the runtime RPM dropping
  `libstdc++.so.6(GLIBCXX_3.4.26)`. The
  [per-library ABI table](d11-abi-checks.csv) and
  [export changes](d11-export-differences.csv.gz) preserve the exact findings.
- **Static resolution.** Across the 23 libraries and the one frozen image
  executable with a dependency on this gRPC package, 3,545 imports resolve
  in the Candidate model. All strong imports resolve (24/24 ELF), with zero
  modeled provider changes for symbols resolved in both variants. The
  remaining 81 imports are weak in both variants and may remain unbound.
  The model uses versioned symbol names, a breadth-first DT_NEEDED search,
  and saved image symlinks for provider aliases. The
  [resolution table](d11-resolution.csv) records the cross-check. The 13
  private or same-name-only image entries were covered in the D-11 preflight
  and are outside the actual current-package consumer closure.
- **HelloWorld linking PASS, QEMU loopback FAIL on both sides.** Snapshot
  ARM `protoc` and the Candidate ARM `grpc_cpp_plugin` generated the same test
  sources for both links. In QEMU with private loopback and the saved target
  loader/libc, each loader mapping selected the intended gRPC libraries.
  Both runs exited 132 with SIGILL in the shared snapshot
  `libabsl_time.so.2508.0.0+0x324c`. Baseline instruction tracing printed
  `strexd r2, r1, r1, [r0]` at that site. Candidate printed five duplicate metric
  registration diagnostics before the trap, while Baseline printed zero.
  The test never exchanged a reply. Simulator inputs, result hashes, and exit
  codes are recorded in the [QEMU summary](d11-helloworld-summary.json).

## D-12 stage 1 — Duplicate registrations and revised map

The saved D-11 log contains five duplicate-registration diagnostics. All five
names originate from static inline registrations in
`src/core/lib/resource_quota/telemetry.h`. Each metric has a weak exported
object and initialization guard in both Baseline `libgrpc++.so.1.76` and
`libgrpc.so.51`, the two gRPC DSOs in the saved Candidate loader listing.
D-11 localized both definitions in each DSO. The two local guards allow the
same metric initializer to run once per DSO and reach the duplicate-name check
in `InstrumentIndex::Register`. The table identifies the exact object and
guard for each metric. [Diagnosis](d12-duplicate-metrics.csv)

There are 18,434 names defined as dynamic exports by at least two of the 24
package DSOs. D-12 retains all of them and adds 16,026 names to D-11 for a
22,200-name map. Additions comprise 12,379 functions, 1,623 objects, 150
guards, 476 vtable/VTT names, 1,385 typeinfo names, 11 TLS names, and two
NOTYPE names. The per-library estimate for 23 runtime ELF files is 123,136 B
in `.dynsym`, 30,784 B in `.gnu.hash`, and 906,388 B in `.dynstr`,
totaling 1,060,308 B. The string proxy counts unique hidden names absent
from that DSO's imports. String suffix sharing, linker packing, and section
GC can change the actual result. [Names](d12-added-names.csv.gz) ·
[Estimate](d12-estimate.csv)

**Preflight PASS, 83/83.** The script replayed D-11's 82 checks and verified
that the D-12 map contains every name from that replay. The additional row
checks retention of all 18,434 multiply defined names. D-11's 15 deleted
configure outputs retain the same link-argv-only coverage described in
stage 1. [Preflight](d12-preflight.csv) · [Summary and hashes](d12-preflight-summary.json)

## D-12 stage 2 — Candidate build failure and Baseline QEMU result

The one Candidate attempt reused the saved D-11 Candidate build root and its
frozen repository configuration. The source commit replaced only the contents
of the version map. The spec and toolchain inputs matched D-11. The launcher
used GBS `--noinit` to build offline with the installed dependencies. Baseline
was reused. GBS exited 1 during the CMake C compiler sanity check. Clang
produced the test object, then CMake reported
`Error running link command: no such file or directory`. The saved execve
records show earlier LLD compiler-identification probes. They do not show an
LLD launch for the failing test link. The missing path is UNKNOWN, and the
new map did not reach a package DSO link. The five RPM files left in the
repository match the archived D-11 RPMs by SHA-256. **Build FAIL, zero new
RPMs.** The single-attempt gate stops this build sequence.
[Build and log hashes](d12-build-summary.json)

The emulator package came from the Ubuntu Noble archive. Its SHA-256
`e94a0792dcb65442162635e5c59edde797de30e883e3b6f41927cb9fcdd1dcb2`
matched the locally cached archive metadata. The 8.2.2 binary ran directly
from the extracted private directory with the frozen ARM loader and libc
and a private loopback network namespace. The same Baseline HelloWorld ELF
used in D-11 exited 0 with `Hello Tizen` and zero duplicate-registration
diagnostics. The Candidate smoke test needs a new D-12 RPM.
[QEMU source, hashes, and result](d12-qemu-summary.json)

| Check | D-12 result |
|---|---|
| Candidate build | FAIL in CMake compiler test link |
| ELF, RPM, .dynstr, .text, .rodata | NOT_TESTED |
| Baseline HelloWorld on QEMU 8.2.2 | PASS, 0 duplicate diagnostics |
| Candidate HelloWorld and diagnostic count | NOT_TESTED |
| Strict ABI | NOT_TESTED |
| Dependency reduction and Candidate symbol resolution | NOT_TESTED |

## D-13 stage 1 — Read-only diagnosis and preflight

The saved CMake log identifies `/bin/armv7l-tizen-linux-gnueabi-clang` as
the failing test link's argv[0]. It resolves to the existing
`/usr/bin/clang-22` inside the saved build root. The host ARM binfmt entry
uses `/usr/bin/qemu-arm-binfmt` with flag `P`. In the saved root that path
resolves to the existing `/usr/bin/qemu-binfmt`. The saved root's `/proc`
and `/dev` have no mounts in the current mount namespace. Mount and binfmt
state at the time of the failure and the exact path that caused ENOENT
are UNKNOWN. [Environment diagnosis](d13-environment.csv)

The script verified the 23 Baseline runtime hashes and inspected the
Baseline plugin support DSO. It also verified and classified 2,808
package-external ET_DYN files from the two saved image filesystems.
2,037 are DSOs by the program-header and SONAME check. The D-13 map
retains 4,806 multiply defined non-function names and 665 non-function
names also defined in an external image DSO. This adds 4,195 distinct
names to D-11, resulting in a map of 10,369 names. The additions include
1,345 objects, 11 TLS, two NOTYPE, 150 guards, 755 function-local statics,
1,435 typeinfo or typeinfo names, and 497 vtable or VTT names.
[Added names](d13-added-names.csv.gz) · [Map](d13-allowlist.map)

The 23 runtime ELF files would hide 36,716 dynamic export entries by
this model, versus 46,204 for D-11 and 7,696 for D-12. This clears the
23,102-entry threshold. The static estimate is 6,718,768 B, comprising
587,456 B in `.dynsym`, 146,864 B in `.gnu.hash`, and 5,984,448 B in
`.dynstr`. The string estimate uses distinct removed names after
subtracting retained imports. It does not account for suffix sharing
or code and read-only data removed by linker GC. The map leaves 11,911
multiply defined function names hidden. Cross-DSO function address
identity and interposition remain at risk.
[Estimate](d13-estimate.csv) · [Counts and hashes](d13-preflight-summary.json)

**Preflight PASS, 84/84.** The script replayed D-11's 82 checks and
verified that the new map is a superset of the tested D-11 names. The
two additional rows check 100% retention of each D-13 name set.
[Preflight](d13-preflight.csv)

## D-13 stage 2 — Build admission blocked by repository transport

All 159 dependency RPMs in the saved Candidate cache match the frozen
Baseline manifest by SHA-256. The saved GBS project configuration also
matches the Baseline configuration SHA. The D-12 private QEMU 8.2.2 binary
matches its recorded SHA. [Build admission evidence](d13-build-admission.json)

The requested D-11 normal initialization supplies the two remote repository
URLs. Local GBS code in `prepare_repos_and_build_conf` allocates a fresh
repository metadata cache. Its `RepoParser.is_standard_repo` fetches
`repodata/repomd.xml` with `no_cache=True`, then reads the selected build
configuration and index from the repository. The 159 cached RPMs satisfy
package content identity. The unchanged command still requires network reads
during metadata discovery.

**Candidate build BLOCKED before launch.** Running that command would exceed
the current no-download instruction. Reusing the cached RPMs through a
local repository would require a different repository argument. Permission
is pending for either reading the two frozen repositories' metadata or
using a local repository with the byte-identical RPMs and saved project
configuration. The single Candidate attempt remains available.

Candidate ELF and RPM sizes, measured differences from D-11, strict ABI,
the dependency-reduction analysis, and the QEMU loopback are **NOT_TESTED**.

## D-13a stage 1 — Frozen local repositories

The local Base and Unified repositories contain the 142 and 17 RPMs from
their respective snapshots. All 159 package SHA-256 and NEVRA records
match the frozen Baseline manifest. `createrepo_c` generated repository
metadata from hard links to the saved payloads. The project configuration
matches SHA-256 `4f9f17e1e3aa7d97b4018c7925491502882c3c1b767735e7b8bb3df1b9d4d489`.
[Manifest](d13a-local-rpms.csv) · [Admission result](d13a-repo-admission.json)

The Candidate uses a fresh GBS root, local Base then local Unified, and an
explicit `-D` with the saved project configuration. `--skip-conf-repos`
and a private network namespace keep the build on those local inputs.
The D-11 launcher specifies `--threads=1`, `-j1`, and the snapshot's
toolchain configuration. Its recorded command has no separate
`_toolchain_override` argument. The D-13a launcher follows that command
for compiler selection to preserve the actual D-11 inputs. The source
spec retains its original map filename with the D-13 map contents.

## D-13a stage 2 — Candidate build and input identity

**Build PASS.** The first attempt exited 0 and produced five RPMs. Local
GBS initialized the new root. The installed RPM database matches 159/159
Baseline NEVRAs, and 159/159 installed header and payload digests match
the local RPMs whose file SHA-256 hashes were verified before the build.
All three tool hashes match D-11, including target Clang, target LLD, and
host accelerator Clang. [Build summary](d13a-build-summary.json)

**Single-variable gate PASS.** The six packaging inputs other than the map
match byte for byte. The installed map source hash matches the D-13
preflight. The 1,848 Clang compile argv and 44 direct LLD argv per side
match after normalizing generated CMake temporary identifiers. The one
temporary response file per side matches at the execve command level
after normalizing its filename. Its archived bytes are unavailable.
All 31 verbose final Clang driver link commands match, covering the
arguments from which the driver generated that file.
[Identity evidence](d13a-identity.json)

## D-13a stage 3 — Measured size, loopback, and ABI

All size deltas use the 23 packaged runtime ELF files and the compressed
RPM files. Holding the D-13 non-function exports increased runtime ELF
size by 1,792,644 B versus D-11. It preserved an 8,666,152 B reduction
versus Baseline, and the runtime RPM is 1,585,476 B smaller than Baseline.
[Per-file ELF comparison](d13a-elf-ab.csv) · [Size table](d13a-size-ab.csv)

| Metric | Baseline B | D-11 B | D-13a B | D-13a minus Baseline B | D-13a minus D-11 B |
|---|---:|---:|---:|---:|---:|
| Runtime ELF files | 24,201,620 | 13,742,824 | 15,535,468 | −8,666,152 | +1,792,644 |
| PT_LOAD file bytes | 24,168,452 | 13,709,652 | 15,502,300 | −8,666,152 | +1,792,648 |
| .dynsym | 950,160 | 209,216 | 361,104 | −589,056 | +151,888 |
| .dynstr | 8,036,030 | 917,595 | 2,048,125 | −5,987,905 | +1,130,530 |
| .gnu.hash | 411,268 | 68,816 | 137,224 | −274,044 | +68,408 |
| .gnu.version | 118,760 | 26,142 | 45,128 | −73,632 | +18,986 |
| .gnu.version_r | 4,240 | 4,176 | 4,176 | −64 | 0 |
| .gnu.version_d | 0 | 0 | 0 | 0 | 0 |
| .text | 7,671,920 | 6,922,900 | 7,157,688 | −514,232 | +234,788 |
| .rodata | 3,974,314 | 3,480,839 | 3,582,638 | −391,676 | +101,799 |
| .data.rel.ro | 185,044 | 163,984 | 175,740 | −9,304 | +11,756 |
| .rel.dyn | 406,600 | 364,960 | 384,944 | −21,656 | +19,984 |
| Runtime RPM | 5,158,004 | 3,299,580 | 3,572,528 | −1,585,476 | +272,948 |
| Both debuginfo RPMs | 71,797,592 | 71,347,532 | 71,479,988 | −317,604 | +132,456 |
| All five RPMs | 79,946,572 | 77,637,976 | 78,043,312 | −1,903,260 | +405,336 |

**QEMU loopback PASS.** The private QEMU 8.2.2 binary and saved D-12 probe
match their recorded SHA-256 hashes. The loader selected the Candidate
gRPC DSOs with the same saved target loader and libc. The isolated
loopback exited 0 and returned `Hello Tizen`. Baseline and Candidate
each emitted zero duplicate-registration diagnostics.
[QEMU results](d13a-qemu-summary.json)

**Consumer resolution PASS for strong references.** An inventory pass
checked the 2,815 package-external dynamic or executable ELF files
against their frozen image hashes, with all 23 package ELF verified in
the Baseline. It found one external consumer, `aurum-bootstrap`. The
versioned static lookup model resolves all strong undefined symbols
across the 23 libraries and that consumer. It resolves 3,556 imports,
leaves 81 optional weak references unbound as in Baseline, and finds zero
changes in provider for imports resolved on both sides.
[Resolution table](d13a-resolution.csv) · [Weak reference details](d13a-resolution-unresolved.csv)

**Strict ABI FAIL.** SONAME and the checked security flags match 23/23.
All 19,259 allowlisted export entries match the required name, version,
type, binding and visibility. Four libraries have different version
requirements. The ordered dependency list differs 1/23. All five RPMs
keep their Provides and four keep their Requires. The runtime RPM
drops `libstdc++.so.6(GLIBCXX_3.4.26)`.
[ABI checks](d13a-abi-checks.csv) · [Export differences](d13a-export-differences.csv.gz) ·
[RPM checks](d13a-rpm-ab.csv)

**Dependency reduction criteria PASS.** The single removed
`DT_NEEDED` entry is `libz.so.1` in
`libgrpc_authorization_provider.so.1.76.0`. Its Candidate imports have no
name-and-version match to the frozen zlib provider exports, no version
need on zlib, and zero modeled bindings to zlib. All strong references
in the affected DSO and the image consumer closure resolve. HelloWorld
passed, and its loader list excludes the authorization-provider DSO, so
the deleted edge has static validation only. D-11 also removed the two
upb dependencies that D-13a retains. The strict ABI disposition remains
FAIL and acceptance of this dependency reduction is for PM review.
[Exact DT_NEEDED comparison](d13a-needed-difference.json) · [Static proof](d13a-verification.json)

## D-13a stage 4 — GNU version requirements

**PASS.** Comparing provider and version pairs in `.gnu.version_r` for the
four affected ELF files found zero additions and four removals.

| Library | Provider | Removed version |
|---|---|---|
| libgpr | libc.so.6 | GLIBC_2.38 |
| libgrpc | libstdc++.so.6 | GLIBCXX_3.4.26 |
| libgrpc_authorization_provider | libstdc++.so.6 | GLIBCXX_3.4.26 |
| libgrpc_unsecure | libstdc++.so.6 | GLIBCXX_3.4.26 |

This satisfies the PM's condition on version requirements for accepting the
dependency reduction. The strict ABI comparison remains FAIL as recorded
in stage 3. [Pair comparison](d13a-version-needs-diff.csv)
