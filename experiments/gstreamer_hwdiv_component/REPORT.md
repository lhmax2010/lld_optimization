# GStreamer Core hardware divide: controlled component relink

**OBJECT_BUILD PASS · CORE_RELINK PASS · STATIC_ABI PASS · ISA_OBSERVED_ONE_BOARD · RPM NOT_TESTED · RUNTIME NOT_TESTED.** The target is the RPi4 ARMv7l/Thumb-2 development build, not a TV product result. No device, package rebuild or platform-wide ISA switch was used.

## Input and variable

Reused the exact GStreamer 1.24.11-42 Baseline build root from the matched 409-dependency GBS build, actual Core `ld.lld` execve argv and the prior single-object `gstutils.c.o` A/B. The original compiler argv had `-march=armv7-a -mtune=cortex-a8 -mfpu=neon -mfloat-abi=softfp -Os`; the Candidate added only `-mhwdiv=thumb`. The Clang SHA-256 was `a4503090eb8ae65bf9a26778cfb38d962b2ce719c79ed5385a888940835cf92a`; actual LLD SHA-256 was `16ca0f9ba691a4cd96e61bed60b3655dad146293b89a58778b61a6f58bf8309d`. The saved Candidate object SHA-256 `7bd67c5f365f74613d538c7c59b5abf0427717bcfdc6835b785a41480478153f` matched the earlier object experiment.

The re-link reproduced the entire original Core link argv, replacing only one input object path for the Candidate. Baseline replay SHA-256 `cfa1e0ee37c256614b41909348fd9c3f84228c830586f0d83826055f310f0038` **exactly matched** the original unstripped Core DSO. Candidate SHA-256 was `6b42d98c45213fca0f336a8f4c8e82cd43cb7d51c0069cae1a6a68a4050784c6`. Raw generated objects, DSOs, link argv and logs remain only in the workspace. Reproduction scripts are [relink.py](relink.py) and [analyze.py](analyze.py); selected identities and results are [relink-results.json](relink-results.json), [analysis.json](analysis.json) and [ISA_PROOF.json](ISA_PROOF.json).

## Measured static result

| Metric | Baseline | Candidate | Difference |
|---|---:|---:|---:|
| Unstripped Core ELF | 3,727,220 B | 3,725,580 B | **−1,640 B (−0.044%)** |
| `.text` | 550,516 B | 549,772 B | **−744 B (−0.135%)** |
| PT_LOAD `p_filesz` sum | 909,508 B | 908,772 B | **−736 B (−0.081%)** |
| PT_LOAD `p_memsz` sum | 913,952 B | 913,952 B | 0 B |
| `.ARM.exidx` | 18,576 B | 18,584 B | +8 B |
| PT_GNU_RELRO `p_memsz` | 11,728 B | 12,464 B | +736 B |
| `.rodata`, `.data.rel.ro`, `.dynsym`, `.dynstr`, `.rel.dyn` | Same | Same | 0 B |
| Main RPM | — | — | **NOT_TESTED** |

The Candidate object had 34 `sdiv` and 5 `udiv` instruction lines with `llvm-objdump --mattr=+hwdiv`; the 39 corresponding 32-bit `__aeabi_*div*` relocations in the Baseline object were absent. Twelve 64-bit divide-helper relocations remained unchanged. This proves the intended Thumb hardware-divide code generation, while preserving the softfp ABI. The existing saved RPi4 CPU evidence shows `idiva/idivt` on all four cores of that one board; it does **not** establish the ISA contract for every RPi4 or future TV SKU.

SONAME, DT_NEEDED, dynamic symbol name/type/binding/visibility/section tuples, symbol-version table, relocation type counts, PT_LOAD permission flags, GNU_STACK, GNU_RELRO **file** size and `readelf --unwind` parsing matched or passed. RELRO virtual extent grew 736 B with changed alignment/padding, even though PT_LOAD virtual byte sum was unchanged. No new W+X PT_LOAD or TEXTREL was observed. EHABI **semantic** equivalence and actual divide-path functionality remain untested. The tiny PT_LOAD file-byte change is not a measured RSS/PSS or performance improvement.

## Decision

**Conditional targeted experiment only.** This controlled re-link shows a real but very small Core DSO size reduction. Do not change the global ISA baseline or claim RPM/system gain. Before wider use, confirm the RPi4 deployment CPU feature contract, rebuild the package with only this flag, run the affected GStreamer math paths and media pipelines, compare RPM bytes/build resources, and measure real ARM CPU/time. Stop on unsupported CPU, functional/ABI/EHABI regression, or no meaningful package/runtime benefit.
