# EHABI-fixed Safe ICF: saved-object component relinks

**Overall: PARTIAL.** All 169 surviving GStreamer/Dali3 ELF link outputs passed exact original-linker SHA replay and static R1/R2 ABI, security, and unwind-format checks. The named-function EHABI audit found **0 mixed groups among 397 groups**. Unnamed folded sections, actual C++ exception behavior, RPM, and device behavior remain unverified. This is a **post-fix component result**, separate from the earlier pre-fix Safe ICF image result.

## Arms and input coverage

The linker was the formal `tizen_base` + EHABI E-tree LLD 22.1.8 (SHA-256 `92770139c2888ea02d4619e96a78f7a6fddc70b834b0d2b9aecfc294207170a5`). Each target used the saved final linker argv and the existing native objects/dependencies:

| Arm | Linker and variable | Gate |
|---|---|---|
| R0 | Original LLD and saved argv | Output SHA-256 must equal the previously built unstripped ELF |
| R1 | E-tree LLD, saved argv plus `--icf=none` | New-linker baseline |
| R2 | E-tree LLD, saved argv plus `--icf=safe --print-icf-sections` | R1→R2 changes only ICF mode; printing is diagnostic |

The original GStreamer trace contained 231 distinct link output names. **159 surviving ELF outputs** could be replayed exactly (including Core, base and GES); 69 absolute Meson temporary probes and the missing `a.out`, `sanitycheckc.exe`, `sanitycheckcpp.exe` had no retained original output and were excluded by the R0 gate. All 10 Dali3 saved ELF outputs were replayed. No RPM was rebuilt. Dali3 CMake dependency-file writes were overlaid onto private writable files inside the isolated replay, leaving the original argv and input root unchanged; an initial read-only-root failure is retained in local logs.

R0 matched the original SHA for **169/169 replayable ELF**. R0→R1 changed file bytes (+17,448 B across the 159 GStreamer outputs; +1,104 B across 10 Dali3 outputs), while `.text` and summed PT_LOAD file bytes were unchanged in both sets. The R1→R2 columns below therefore isolate the ICF effect from the linker replacement.

## Static R1→R2 measurements

| Saved outputs | R1 ELF bytes | R2 ELF bytes | Δ ELF | Δ `.text` | Δ `.ARM.exidx` | Δ `.ARM.extab` | Δ PT_LOAD file bytes |
|---|---:|---:|---:|---:|---:|---:|---:|
| GStreamer 1.24.11, 159 outputs | 61,384,164 | 61,366,900 | −17,264 (−0.0281%) | −14,892 (−0.1803%) | −408 | −1,440 | −17,296 |
| Dali3 3.0.0, 10 outputs | 69,686,972 | 69,515,916 | −171,056 (−0.2455%) | −72,820 (−4.2015%) | −8,632 | −89,360 | −171,060 |

These are sums over the selected saved link outputs, **not RPM or image savings**. The large Dali3 `.ARM.extab` reduction is visible in PT_LOAD, but no residency or PSS reduction has been measured. GStreamer includes saved build outputs, not a proven one-to-one installed-RPM inventory.

| Largest changed ELF | Δ ELF | Δ `.text` | Δ `.ARM.extab` | Named EHABI fold groups |
|---|---:|---:|---:|---:|
| Dali3 core adaptor | −120,240 B | −36,448 B | −79,220 B | 206 |
| Dali3 Vulkan adaptor | −25,504 B | −17,780 B | −5,432 B | 88 |
| Dali3 GLES adaptor | −22,960 B | −16,904 B | −4,420 B | 65 |
| GStreamer deinterlace plugin | −9,216 B | −9,216 B | −12 B | 2 |

Full per-output hashes and metrics: [components.csv](components.csv). Selected raw-log/analysis hashes: [raw-evidence-sha256.csv](raw-evidence-sha256.csv). Complete replays, `--print-icf-sections`, `llvm-readelf --unwind`, and EHABI audit outputs remain in local evidence storage.

## Compatibility and EHABI coverage

- For all 169 R1/R2 pairs, SONAME, DT_NEEDED, exported and imported dynamic symbols (types, binding, visibility and versions), version tables, ELF class/architecture, load permissions, GNU_STACK flags, RELRO presence, BIND_NOW and TEXTREL state were unchanged by the static comparator. `.dynsym` bytes were unchanged. One GStreamer V4L2 DSO lost four `R_ARM_RELATIVE` entries (−32 B) when ICF folded duplicate `.data.rel.ro` lookup tables. The two original table sections each contained four `R_ARM_ABS32` relocations to `.rodata.str1.1`, with identical implicit addend words `0, 2, 4, 6`; the printed ICF selection names both VP8/VP9 table inputs. This explains the relocation-count change in that target; runtime behavior remains untested.
- `llvm-readelf --unwind` completed with exit 0 on all R0/R1/R2 outputs. The ICF diagnostics reported 101 `.text` and 115 `.ARM.extab` section removals in GStreamer; Dali3 reported 2,454 `.text` and 2,626 `.ARM.extab` removals. The remaining diagnostic lines are other section kinds.
- Uniquely named symbol/address reconstruction identified 31 GStreamer and 366 Dali3 new function fold groups. The existing `icf_ehabi_audit.py` classified **all 397 as SAME**, with 0 DIFFERENT; 67 and 1,700 distinct pre-fold address removals, respectively, were represented. This does not cover all 101/2,454 printed `.text` removals or independently prove every `.ARM.extab` association. The existing survivor script has no differing group to inspect. **Full EHABI semantic equivalence is NOT_VERIFIED.**
- `icf_ehabi_audit.py` compares unwind descriptors/personality/LSDA where parseable; the component audit cannot replace an actual ARM exception regression. Function, loader, QEMU and device tests: **NOT_TESTED**. RPM, PSS and performance: **NOT_TESTED**.

## Decision

The repair preserves measurable ICF savings in Dali3 and smaller savings in the available GStreamer outputs, with no static ABI/security regression in this replay set. It supports **targeted component-level validation**, not Safe ICF platform enablement. Before a product decision: resolve the remaining unnamed-fold EHABI coverage; run real ARM exception/functional regression; confirm owner ABI and security gates. Historical pre-fix image numbers and these post-fix component numbers must not be added or presented as one image result.

Evidence commands (paths supplied locally): `python3 relink_icf_postfix.py --root … --trace … --cwd … --target … --new-lld … --results …`, `python3 analyze_icf_relink.py … --llvm-readelf …`, `python3 audit_icf_ehabi_groups.py …`, and `python3 icf_ehabi_audit.py R1.elf unique-symbol-fold-groups.csv ehabi-audit.csv`. All replayed links ran serially in isolated read-only input roots; only private output/dependency files were writable.
