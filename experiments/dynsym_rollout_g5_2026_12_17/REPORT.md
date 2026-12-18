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
