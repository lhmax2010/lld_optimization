# G-2 dynamic export screen

## Step 1. Package rollup

All 2,837 primary rootfs ELF match the saved D7 per-file SHA, the image
inventory, and the extracted files. The D7 per-file CSV itself matches the
archived SHA. Rows with O4 matches also match the O4 file SHA. The 11 ELF
without a recorded package owner appear in an UNKNOWN bucket and are
excluded from package feasibility ranking.

Package rows use installed RPM ownership. The size ranking counts dynamic
FUNC and OBJECT entries with no same-name undefined entry anywhere in the
D7 scope. It excludes PIE executables from the DSO pool. The proxy sums
symbol entries, distinct candidate name offsets, and up to four hash bytes
per name capped by each DSO's GNU hash size. String table suffix sharing,
remaining dynamic strings, and link-time GC make these proxies approximate.

A direct importer needs a recorded SONAME or basename from the package and
has at least one same-name import. The edge table also retains DT_NEEDED
edges with zero name matches. In-package and external importer counts
are separate. Lookup evidence means that the same ELF imports a lookup
API and contains the exact DSO name in a file-backed allocated data section.
It establishes co-occurrence. Computed names, manifests, and lookup
wrappers can escape this census.

A private path, plugin directory, O4 namespace hit, exact ELF linker
record, and SDK evidence are recorded independently. Header-confirmed SDK
uses retained metadata or a cached RPM with matching SHA and header paths
listed by RPM. A matching devel name without header evidence remains
unverified. Plugin paths are structural indications. O4 namespace matches
do not establish archive provenance.

[Package rollup](packages.csv) · [Per-ELF proxies](elf-proxies.csv) ·
[Direct dependency and import edges](needed-consumers.csv) ·
[Lookup candidates](dynamic-lookup-literals.csv) · [Identity hashes](census-summary.json)

## Step 2. Feasibility and trial selection

**0/10 cleared the build gates.** Exact file evidence confirms the 22.1.8
LLD marker for five packages. The published-payload records do not identify
the linker executable SHA or establish that it was the Tizen build of LLD.
The other five packages lack a conclusive exact-file linker identification.
The nntrainer Meson probe is not a final-link record.

The public RBS indices exposed four Unified and ten Base snapshots. All
28 source/binary primary records passed the repomd checksum check. All ten
source packages have current metadata matching the Baseline source NEVR
and VCS. Nine have four matching Unified snapshots. ICU has nine matching
Base snapshots out of ten with ICU metadata. Four Base snapshots list the
same published libicu RPM SHA as the retained Baseline record. The other
nine packages have no matching RPM SHA in the catalog. Metadata therefore
establishes public source availability and four existing ICU RPM matches.
Rebuilt ELF byte identity remains **UNKNOWN** for all ten.

| Rank | Installed package | Proxy, bytes | Exact linker evidence | Source matches / matching binary RPM SHA | Consumer and spec feasibility |
|---:|---|---:|---|---:|---|
| 1 | openusd | 5,891,397 | 19 LLD 22.1.8 markers | 4 / 0 | 19 direct importers, one external. CMake. SDK and plugin scope open. |
| 2 | org.tizen.vc-engine-default | 3,645,084 | UNKNOWN for five ELF | 4 / 0 | Private app with two direct importers and one lookup candidate. CMake. Rebuild versus prebuilt staging UNKNOWN. |
| 3 | nnfw | 2,255,713 | UNKNOWN for six ELF | 4 / 0 | Six direct importers, dynamic backend and SDK scope open. CMake. |
| 4 | org.tizen.stt-engine-default | 2,207,962 | UNKNOWN for 17 ELF | 4 / 0 | Private app with 15 direct importers. CMake. Vendor binary and dynamic paths still open. |
| 5 | webapi-plugins-profile_common | 1,570,491 | 45 LLD 22.1.8 markers | 4 / 0 | 46 direct importers, two external lookup candidates. Ninja present, frontend and targeted hook UNKNOWN. |
| 6 | nntrainer-core | 1,304,905 | UNKNOWN for one ELF | 4 / 0 | Four external importers and devel siblings. Meson. Setup-time LDFLAGS alone would leave target granularity unproven. |
| 7 | inference-engine-tflite | 1,081,268 | One LLD 22.1.8 marker | 4 / 0 | One CMake backend. Config-driven loader evidence. A target-specific spec hook is plausible and remains unverified. |
| 8 | nnstreamer-tensorflow2-lite | 1,075,399 | One LLD 22.1.8 marker | 4 / 0 | Named plugin directory, source also delivers other filters and SDK packages. Meson. Requires filter-only scope. |
| 9 | libicu | 925,048 | UNKNOWN for six ELF | 9 / 4 | Header-confirmed SDK and 20 external direct importers. Autoconf requirement. Existing version/export controls to check. |
| 10 | dali3-ui-foundation | 670,008 | One LLD 22.1.8 marker | 4 / 0 | Eight external direct importers, multiple devel siblings. CMake. Candidate would need a targeted hook and ABI list. |

The provider tables check direct SRPM requirements against armv7l/noarch
binary metadata, including version constraints where an exact provider
version is listed. For the latest matching Unified snapshot
`20261214.135307`, the **pilot lacks `cmake` and `python` in Unified
itself**, with both found in Base metadata. The backup lacks ten
providers within Unified itself. `pkgconfig(edgetpu)` is the only
direct requirement for the ten packages without a matching provider
in any of the examined public metadata. A presence in another snapshot
is evidence of availability, and the correct Base pairing, transitive
dependency resolution, project macros and full build inputs remain UNKNOWN.

**Trial to investigate first** `inference-engine-tflite`. One packaged
DSO, 7 direct source requirements, and a narrow observed backend interface.
The interface DSO contains `EngineCommonInit`, `EngineCommonDestroy`,
and configuration-file paths alongside the loader imports. This is a
smaller closure to confirm than a public SDK or a source package with
multiple output plugins. Its exact linker identity and full consumer
closure remain open.

**Backup** `nnstreamer-tensorflow2-lite`. One plugin DSO and a similar
metadata proxy. It ranks second because the producer also builds other
filters and SDK packages, making a package-wide LDFLAGS injection too broad
until the plugin target can be isolated. The missing `pkgconfig(edgetpu)`
provider is a separate unresolved metadata dependency.

An anonymous version script plus `--undefined-version` is a possible
link-time mechanism. For every row, spec-only injectability remains
UNKNOWN until the exact spec, the target link command, and any original
version-script inputs are checked. No RPM payload was downloaded.

[Public requests and metadata hashes](metadata-access.csv) ·
[Repository completeness](metadata-repositories.csv) ·
[Feasibility gates by package](feasibility.csv) ·
[Snapshot and RPM SHA comparison](snapshot-matches.csv) ·
[Build requirements and provider locations](direct-build-requires.csv)

## Step 3. Pilot allowlist preflight

**Do not build.** The pilot's tentative metadata proxy is **941,026 bytes**,
above the **500,000-byte** gate. The runtime and build-time consumer
closures remain incomplete.

The installed backend DSO contains 9,195 dynamic export names. An
independent `readelf --dyn-syms --wide` comparison matched all 9,195 names
to the allowlist and conditional-hide partition. The screen retains 1,857
names and provisionally marks 7,338 entries for hiding.

| Screen result | Count or bytes |
|---|---:|
| Retained FUNC names | 1,026 |
| Retained OBJECT names | 829 |
| Retained TLS names | 2 |
| Baseline dynamic export entries selected for conditional hiding | 7,338 |
| .dynsym proxy | 117,408 |
| .dynstr proxy | 794,266 |
| .gnu.hash proxy | 29,352 |
| Total proxy | 941,026 |
| Hidden function names multiply defined **inside the package** | 0 |
| Hidden function names also defined by an **outside DSO** | 7,333 |

The D-2 screen retains all 30 export names with an undefined-name match
in the image, all 925 non-Itanium-mangled exports, the two observed factory
names, and the 25 C++ exports matching `InferenceEngineInterface` or
`InferenceEngineImpl` mangled namespace components. These groups overlap.
The all-C retention rule conservatively covers C declarations even where
an exact SDK header set has not been established. The C++ rule covers
the observed interface and backend namespaces. It does not certify the
public namespace boundary for any SDK or embedded third-party code.

D-13 further retains non-functions defined by two package DSOs or any
outside image DSO. The screen preserves 881 names via the outside-DSO
rule. It treats OBJECT, TLS, COMMON and NOTYPE as non-functions and also
applies the guard, local-data, RTTI and vtable prefixes from D-13.
Because there is one packaged DSO, the within-package duplicate-function
count is zero. The 7,333 outside DSO matches include names in the
NNStreamer TensorFlow Lite filter. Name overlap is evidence for checking
preemption and co-loading, without resolving process load order or
proving that all definitions are ABI- or behavior-equivalent.

The dynstr proxy counts the union of hidden string byte ranges, excluding
bytes shared by retained dynamic symbols, loader strings and version
names. The GNU hash proxy uses four bytes per hidden symbol capped by the
section size. Actual final table layout, hash resizing, code/data GC,
ELF and RPM changes remain unmeasured.

The rootfs has zero DT_NEEDED users of the pilot DSO. The SHA-checked
interface DSO imports `dlopen` and `dlsym` and contains factory and
configuration-path strings. `libmv_inference.so` has a direct dependency
on that interface DSO. Neither of the two named configuration files is
present at those paths in the extracted rootfs. Runtime backend selection
and alternate plugin lookup paths remain UNKNOWN. D-11's unshipped
build-time link outputs and final argv are unavailable in the input set.
The pilot would need the exact source/package contract, backend settings
and tests, and build-time link outputs to establish the closure.

[Allowlist screen](pilot-allowlist-screen.csv) · [Per-ELF proxy](pilot-proxy.csv) ·
[Consumer evidence](pilot-consumer-evidence.csv) · [Summary](pilot-summary.json)

## Reproduction entry points

- `census.py --help` describes the saved D7, O4, ELF inventory, linker
  evidence, rootfs and frozen repository inputs. Its per-symbol index is local.
- `snapshot_metadata.py --help` records public metadata requests and hashes.
  `feasibility.py --help` combines its local catalog with retained Baseline
  metadata. The latter uses the host Python RPM binding for EVR comparisons.
- `whitelist_preflight.py --help` consumes the verified local index, ELF
  inventory and extracted rootfs. It verifies the pilot and interface ELF
  SHA before scanning them.
