# B1 — GStreamer `-Bsymbolic-functions` exact relink

**Status: PARTIAL. Evidence: E3 for 157 exact local link replays and ELF comparison; E0 for runtime behavior.** This was a link-only experiment using the saved GStreamer 1.24.11 inputs. No RPM was built and no device or QEMU run was performed.

## Gate interpretation and method

The saved commands are final **LLD argv**, so the Clang-driver spelling `-Wl,-Bsymbolic-functions` becomes the single LLD token `-Bsymbolic-functions`. The token was inserted immediately before the first `-lgcc`, the same final-link position used for D6. This changes exactly one link option. Each original command was first replayed as R0; **157/157 R0 SHA-256 hashes matched the saved ELF**. No mismatched target entered the Candidate analysis. The [replay script](replay.py), [paired data](paired-157.csv), [summary](summary.json), and [affected functions](interposition-affected.csv) permit independent checking. Raw link logs and binaries remain local.

Writable relocation pages use 4 KiB pages, count a page once per ELF, and treat JUMP_SLOT as eager only under BIND_NOW, matching M1's static accounting. Page counts are virtual relocation-target exposure, not measured PSS or Private Dirty. The 157 ELF size totals are **unstripped local link outputs**; they are not packaged ELF, compressed RPM, or image-size measurements. The one changed library is CUDA support and may not be installed or exercised on the target product.

## Results

| Metric, 157 ELF | R0 | Candidate | Delta |
|---|---:|---:|---:|
| ELF bytes | 61,239,604 | 61,234,012 | -5,592 (-0.0091%) |
| `.text` bytes | 8,248,288 | 8,248,252 | -36 |
| PT_LOAD file bytes | 13,639,036 | 13,636,784 | -2,252 |
| `.rel.dyn` bytes | 149,560 | 149,560 | 0 |
| `.rel.plt` bytes | 224,240 | 223,608 | -632 |
| `.got` bytes | 8,716 | 8,716 | 0 |
| `.got.plt` bytes | 114,004 | 113,688 | -316 |
| JUMP_SLOT entries | 28,030 | 27,951 | -79 |
| GLOB_DAT entries | 1,750 | 1,750 | 0 |
| Writable relocation-target page incidences | 396 | 396 | 0 |
| Eager relocation-target page incidences | 371 | 371 | 0 |

Only **1/157** ELF changed: `libgstcuda-1.0.so.0.2411.0` (586,256 → 580,664 bytes). All 157 retain the same exported symbols, SONAME, ordered DT_NEEDED, and checked ELF security flags (GNU_RELRO, executable stack, W+X PT_LOAD, TEXTREL, dynamic flags). These checks establish a static ABI surface match, not behavioral equivalence.

## Interposition and compatibility

The CUDA library lost 79 JUMP_SLOT bindings to functions it also exports. The [symbol list](interposition-affected.csv) records each name. None has another definition among these 157 GStreamer ELF, but external libraries, plugins and `LD_PRELOAD` are outside that closed set. The CUDA loader source uses `g_module_open` and `g_module_symbol` to resolve driver entry points through a vtable; this does not prove that the 79 **GStreamer wrapper** exports may safely lose interposition. An application or diagnostic shim that overrides one of those exports can observe a behavior change even though the export remains present.

The byte saving is small and no writable relocation-target page was eliminated. **Do not advance this option to package or global enablement on this evidence.** A focused owner review of CUDA wrapper interposition semantics would be required before any package A/B. No RPM, functional, device-memory or device-performance claim follows from these relinks.

## PM matrix and HQ edit suggestions

Record B1 as a static one-option result: 157/157 exact R0, one changed CUDA ELF, -5,592 unstripped link bytes, zero relocation-target pages removed, interposition risk unresolved. Do not list it as a product optimization or PSS gain. No matrix or HQ file was edited.
