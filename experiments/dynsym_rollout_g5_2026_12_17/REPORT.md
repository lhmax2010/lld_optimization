# G-5 WebAPI plugins read-only preflight

## Steps 1–2. Published linker provenance and lookup closure

**45/45 Tizen package provenance.** All 45 published ELF SHA-256
match the G-2 image inventory. Each pairs with its published
debuginfo by GNU debuglink CRC. The debug `.comment` identifies
`Linker: LLD 22.1.8` for 45/45. Build IDs are absent in both copies.
The same snapshot's public build log records all 45 module link actions,
the Tizen ARM Clang drivers, and the Base `llvm-22.1.8-1.7`,
`clang-22.1.8-1.7`, and `clang-accel-x86_64-armv7l-0.4-1.2` inputs.
The Base RPM VCS/SHA provenance is pinned by the G-3 input ledger.
The SRPM selects Clang and GYP's Linux linker defaults to the C++ driver.
There is no vendor or bundled linker evidence for these 45 ELF.
The public log does not expose per-link execve or the executing binary SHA.
Record those in any subsequent Baseline. [ELF provenance](linker.csv) ·
[Build summary](linker-summary.json) · [Pinned toolchain](toolchain-reference.csv)

**Fixed lookup name PASS.** The LWE SRPM and Chromium debugsource
package have the exact VCS revisions recorded in the image. Relevant
loader call sites use only the fixed literal `XW_Initialize`.

| Loader or tool | Path selection | Lookup source |
|---|---|---|
| LWE `liblightweight-web-engine.common-impl.so` | `TizenDeviceAPILoaderForEscargot.cpp:103–121` constructs `LIBDIR/tizen-extensions-crosswalk/libtizen_<api>.so`, with fixed tizen, sensorservice, webapis, and sa forms. Image aliases point to the common profile. | `third_party/deviceapi/src/Extension.cpp:85,95` |
| Chromium `libchromium-impl.so` | `xwalk_extension_manager.cc:117,137–169,318–320` scans `XWALK_EXTENSION_PATH/lib*.so` and JSON metadata. Relative `lib` entries get the directory prefix. It also supports a delegate-selected replacement and preloaded handles. | `tizen_src/chromium_impl/components/xwalk_extensions/browser/xwalk_extension.cc:452–472` |
| WRT Node `libnode-runtime.so` | `wrt/src/service/node/xwalk_extension_node.cc:246–284` scans the configured service directory with `lib*.so` and JSON metadata. This third image loader appears in the SHA-checked `XW_Initialize` scan, in addition to the two G-2 filename-literal ELF. | `wrt/src/service/node/xwalk_extension_node.cc:552,560` |
| Build-time `desc_gentool` | The SRPM's `src/tool/desc_gentool.cc:189` opens its input module path. The public build builds this tool with unit tests disabled. | `src/tool/desc_gentool.cc:198` |

The Chromium WRT browser additionally preloads `libtizen.so`,
`libtizen_common.so`, `libtizen_application.so` and
`libtizen_utils.so` with `RTLD_NOW | RTLD_GLOBAL` at
`wrt/src/browser/wrt_xwalk_extension_browser.cc:31–47`.
The preload itself uses no symbol-name lookup and leaves those DSOs
globally visible. Their exports warrant protection independent of
the fixed Crosswalk lookup. The vendor linker used by Chromium
itself pertains to the consumer ELF. [Lookup evidence](closure.json) ·
[Public inputs, URLs and SHA](public-inputs.tsv)

## Steps 3–5. Dependency graph, injection and size proxy

**40 leaves are eligible for a future experiment.** There are 43
DSOs with zero image DT_NEEDED users. Two providers are held out:
`libtizen_common.so` has 46 users (44 inside the package and two
Cordova DSOs outside it), and `libtizen_notification.so` has one
(`libtizen_alarm.so`). Three more zero-user DSOs are protected by
the Chromium global-preload evidence: `libtizen.so`,
`libtizen_application.so`, and `libtizen_utils.so`.
All 40 leaves import names from common through a direct dependency.
Alarm also imports names from notification. The edge CSV lists the
matched import names for each dependent leaf. The devel RPM ships
32 headers under `src/common` and has no leaf headers.

**Spec-only injection is feasible** through edge-local flags in the
generated Ninja files. The workflow needs a generated-graph check and
final execve audit in the future A/B. [Target-specific injection](injection.md)

The proxy retains `XW_Initialize`, names imported by any image ELF,
and multi-DSO or external same-name non-functions under D-13, including
guards, RTTI, and vtables. The source-declared build-time
`desc_gentool` use retains the fixed entry point. Non-mangled names
are conservatively retained. No unshipped linked outputs were generated.
The proxy uses the SHA-matched published ELF. String removal counts
distinct hidden byte ranges after retaining overlap with live dynamic
strings. The GNU hash component uses a capped four-byte per entry
approximation.

| Leaf rank | DSO | Metadata proxy B |
|---:|---|---:|
| 1 | libtizen_bluetooth.so | 348,863 |
| 2 | libtizen_calendar.so | 99,263 |
| 3 | libtizen_ml.so | 59,489 |
| 4 | libtizen_mediacontroller.so | 56,881 |
| 5 | libtizen_contact.so | 54,129 |
| 6 | libtizen_iotcon.so | 52,875 |
| 7 | libtizen_systeminfo.so | 43,497 |
| 8 | libtizen_callhistory.so | 40,826 |
| 9 | libtizen_archive.so | 39,257 |
| 10 | libtizen_content.so | 36,386 |

The 40-leaf static estimate totals **1,188,737 B**. This comprises
170,016 B in `.dynsym`, 976,217 B in `.dynstr`, and 42,504 B in
`.gnu.hash`. Protected DSOs contribute zero to that total. Actual
ELF/RPM deltas require a controlled build.

[Graph and image users](dso-graph.csv) ·
[Protected-provider imports](protected-provider-imports.csv) ·
[Per-DSO static estimate](estimate.csv) · [40 eligible targets](leaf-targets.txt)

## Steps 6–7. Baseline feasibility and decision

**Input feasibility PASS.** Live Unified
`tizen-unified-toolchain_20261214.135307` pairs with
`tizen-base-toolchain_20261214.053108` according to the downloaded,
SHA-checked `build.xml`. Both package repository metadata endpoints
responded and the Unified SRPM and released RPM matched their
published hashes. The pair has `webapi-plugins-2.92-0` at the image's
source VCS. The saved matched metadata resolves the original spec
with OBS `expanddeps` for ARMv7l. The SRPM metadata records 78 direct
requirements. The combined Base and Unified repositories resolve the
637-package build closure with **zero missing providers**. All 637
resolver NVRs match the public build log's initial package list. The
resolver's line-440 shell macro warning concerns `%build`. The public
run independently shows `-Dclang=1` and the ARM common profile.

**Baseline byte equality NOT_TESTED.** Same SRPM, project config and
dependency versions make a reproduction plausible. Retain the actual
snapshot config and RPM content hashes, Clang and LLD binaries,
profile/feature macros, accelerator, and build tool. The published
recipe used `ninja -j8` and generated module metadata with
`desc_gentool`. Generated inputs, exact tool execution and strip or
debuglink handling can still cause byte drift. Require an unmodified
Baseline to match all the published ELF SHA values before starting
any Candidate. A mismatch stops the A/B.

**Decision: BUILD in a subsequent experiment, limited to the
[40 leaf modules](leaf-targets.txt).** Keep the two DT_NEEDED providers
and the three additional global preloads out of the maps. Archive the
Baseline's build-time consumer argv and confirm that the fixed entry
point rule covers the generated metadata tool. Any failed linker,
provider, generated-edge or byte-identity check stops the Candidate.
No package was built, relinked or run in this preflight.

[Dependency result](baseline-admission.json) · [637 public inputs](baseline-dependencies.csv)
