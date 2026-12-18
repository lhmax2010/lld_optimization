# G-6 WebAPI common-profile leaf A/B

## Step 1. Frozen inputs — PASS

The G-5 Base `20261214.053108` and Unified `20261214.135307` pair
supplies the 637-package build closure. 140 RPMs were reused by
SHA-256 and 497 were downloaded from the two official snapshot
repositories. All 637 matched their public SHA-256. Regenerating
local metadata with createrepo_c and resolving the original spec from
the two local repos returned the same 637 package identities.
The original source RPM and published reference RPM are retained
from G-5. The local build keeps the snapshot project configuration
and the publication's eight Ninja jobs.

[URL and SHA ledger](frozen-inputs.csv) · [Freeze summary](freeze-summary.json)

## Step 2. Unmodified Baseline — PASS

The first isolated GBS build exited 0. All **45/45 ELF** in the common
runtime RPM are byte-identical to the selected snapshot's publication.
The execve trace shows every target's `/usr/bin/ld.lld` invocation
and the corresponding accelerated `/emul//usr/bin/lld` invocation.
The target LLD SHA-256 is
`f31dd87b1262de96c418cb6cbfb1459279312d59afd79c25af454224044b4342`.
Both target and accelerated Clang/LLD identities are recorded.

The actual `desc_gentool` input list, 45 input ELF, binary, argv and
generated output are retained locally. The generated and packaged
`plugins.json` are byte-identical, SHA-256
`6391fea94b3fe32fb2921134df711ca11250a82731c7126621a5dda769787193`.

[Payload comparison](baseline-elf.csv) · [Execve and descriptor summary](baseline-summary.json)

## Step 3. Scoped Candidate — PASS

The Candidate built once with the original tarball and exactly the
same 637 installed RPM identities and four Clang/LLD binary hashes.
The spec alone adds a post-GYP edit matched against the 40 selected
Ninja module edges. A dry run against a copy of the original generated
graph found exactly 40 edges. Each leaf receives its own anonymous
version map and `--undefined-version`. Maps include `XW_Initialize`,
imports from the image and 46 Baseline build ELF, and the D-13
non-function requirements.

The actual execve audit matched 606 compile and 184 link-layer
records per arm after removing only the two approved flags from
the selected edges. Exact map scope is present at both the target
and accelerated LLD layers. All six protected or other packaged
ELF are byte-identical, including the five protected DSOs and
`desc_gentool`.

[Argv audit](candidate-audit.json) · [Control ELF](control-elf.csv) ·
[Map identity](candidate-map-summary.json)

## Step 4. Static size, ABI and generated descriptor

| ELF reduction rank | DSO | Baseline B | Candidate B | Delta B |
|---:|---|---:|---:|---:|
| 1 | libtizen_bluetooth.so | 1,593,684 | 1,151,388 | −442,296 |
| 2 | libtizen_calendar.so | 621,448 | 499,264 | −122,184 |
| 3 | libtizen_ml.so | 1,144,876 | 1,067,128 | −77,748 |
| 4 | libtizen_contact.so | 797,372 | 725,360 | −72,012 |
| 5 | libtizen_iotcon.so | 649,636 | 578,484 | −71,152 |

The 45-ELF total is 14,357,856 → 12,818,956 B, **−1,538,900 B
(−10.72%)**. The runtime RPM is 2,493,088 → 2,270,468 B,
**−222,620 B (−8.93%)**. `.dynsym` falls 170,016 B, `.dynstr`
976,217 B, and `.gnu.hash` 78,048 B. The `.text` and `.rodata`
sizes are unchanged. Per-DSO data covers all requested sections.

**Strict ABI PASS.** SONAME, ordered DT_NEEDED, version needs,
RPM Requires/Provides, runpaths and checked hardening indicators
match. Every selected leaf retains GLOBAL DEFAULT `XW_Initialize`.
**Strong resolution FAIL on both arms.** The published dependency
closure, frozen loader directories and three global preloads supply
**5,894/5,896** strong imports per arm. The two residual names are
identical on both sides and absent from the inspected Chromium, LWE
and WRT Node loader exports. In `src/bluetooth/bluetooth_util.cc:36–42`,
`GetListenerHandle` invokes `picojson::value::is<long>()` and
`get<long>()`. Those are the two undefined symbols. The SRPM's
`src/common/picojson.h:340–380` specializes int64_t conditionally and
has no explicit long specialization for this ARM32 case.

**In-build desc_gentool PASS.** Both original build tools generated
the same 6,858-byte `plugins.json`, also byte-identical to each package's
copy. SHA-256
`6391fea94b3fe32fb2921134df711ca11250a82731c7126621a5dda769787193`.

[Size by DSO](size-ab.csv) · [ABI](abi.csv) · [Imports](resolution.csv) ·
[Residual names](loader-only-symbols.csv) · [Static summary](static-summary.json)

## Step 5. QEMU 8.2.2 — PARTIAL

The first sandbox layout used a target prefix. The frozen
`libnnstreamer.so` is an absolute symlink to
`/usr/lib/gstreamer-1.0/libnnstreamer.so`. Prefixing the open left that
absolute symlink resolving in the wrong filesystem, blocking ML and
`desc_gentool` on both sides. The single environment correction bound
the frozen target library tree at its guest absolute path in the same
private sandbox. It changed neither RPM nor any library bytes.

After the correction, both arms ran twice. All three protected
global preloads succeeded and **39/40** leaves passed `RTLD_NOW`
and `dlsym("XW_Initialize")` in every run. Bluetooth failed on the
same `picojson::value::is<long>()` undefined symbol in all four
runs. This is the first of the two shared Baseline residual imports
from Step 4. The probe checked symbol ownership with `dladdr`
and did not implement an XW host or invoke a factory.

**QEMU desc_gentool PASS.** Each original build tool scanned all
45 module files with its own arm's RPM and the recipe's media-library
preload. All four runs exited zero with byte-identical 6,858-byte
output matching the build-time descriptor. There are 44 emitted
entries in every output. The common support DSO is visited but excluded
from the JSON by the tool's namespace filter, as in the publication.
This tool uses `RTLD_LAZY` and its descriptor checks do not exercise
Bluetooth listener handling.

The size and scoped ABI results are valid. The full 40-leaf
strong-import and immediate-load gates remain **FAIL** due to the
shared ARM32 Bluetooth defect. Keep full-scope promotion blocked
pending component-owner resolution and a repeat of those gates.

[Repeat-by-repeat QEMU results](qemu-trials.csv) · [QEMU evidence summary](qemu-summary.json)
