# Task C — ARM EHABI ICF fix, boundary regression and retained value

**Status:** corrected local patch and targeted lit PASS; full standard suite has two inherited downstream failures; product Safe ICF remains BLOCKED. No Gerrit/QuickBuild/device access or business rebuild. The original candidate is `experiments/ehabi_icf_fix/arm-ehabi-icf-correctness.patch`; this task adds only `exidx-start-addend-guard.patch` and a new lit case. Existing LLVM source/build directories were read, never edited. All rebuilt tools and relinks are under this task directory.

## Root cause and isolated correction

The original candidate compared an ARM code section's one live `.ARM.exidx` unwind word and personality, and conservatively excluded `.ARM.extab` references. It checked that the `R_ARM_PREL31` target symbol belonged to the code section but did **not** check the symbol offset or implicit ARM REL addend in the first exidx word. The new `lit/arm-icf-exidx-start-offset.s` has two sections with identical machine code and CANTUNWIND words; their exidx first-word addends are 4 and 0. The previous candidate folded `.text.offset_b` into `.text.offset_a` (raw `exidx-start-offset-link.log`). That changes the start of an unwind entry and is a correctness hole, even though code bytes and unwind descriptor words are identical.

The additive patch rejects ICF eligibility when the exidx target symbol value or PREL31 implicit addend is nonzero. It is conservative: more than one exidx entry, unknown encoding, extab references and other relocation shapes were already excluded by the original candidate. A separate LLD was incrementally relinked from the existing configured build with this one source-file adjustment. Parent LLD and corrected LLD SHA-256 are `97c4c5e2d894567a9a246c5334cc8d9ca581a548dda53e9da5989789bfa6ce85` and `494f73c2862ab6658efba8aa1aec96efcb2f08cf8e4aeb478b965d137e5ccbcb`.

Four targeted standard lit/FileCheck tests passed with corrected LLD: original ARM descriptor matrix (Safe and All ICF), new start-offset boundary (Safe and All), existing `arm-icf-exidx.s`, and non-ARM fold boundary. `targeted-results.json` independently records equal CANTUNWIND/inline folding, unequal/extab retention, start-offset no-fold, x86 unchanged folding and successful `llvm-readelf --unwind` parsing. Corrected LLD produces three exidx entries in the start-offset case; the extra sentinel entry is linker generated. No ARM exception program was executed.

## Standard suite and same-configuration Parent control

The previous candidate's `check-lld` discovered 3,183 tests: 2,545 passed, 636 unsupported, two failed (`ELF/arm-bl-v6.s`, `ELF/arm-thunk-multipass-plt.s`). The corrected isolated LLD produced **exactly the same** counts and failed names in `full-check-lld.log`. An unmodified `ICF.cpp` was compiled with the **same CMake flags and object archive**, relinked against the same Safe ICF downstream source, then run on the exact two assembled test inputs. Both FileCheck expectations failed in the same way (`same-config-parent-control.json`). Therefore neither of these two failures is introduced by the EHABI guard; the downstream Safe ICF default changes the thunk layout expected by legacy tests. They still prevent a literal all-green `check-lld` claim. Older unpatched Tizen LLD is not the same-configuration Parent control and was kept separate in `parent-control.json`.

## Bounded LWE object relink

The already built LWE **1.5.11** object graph and `starfish.shared_library.rsp` from the separate Machine Outliner experiment were reused unchanged (response SHA-256 `77cccf4c7400a0872625a27bf2cd6ba10d515b6f4d12fdaed29946e34e0a9c0b`). These are **not** the current 1.6.0 image objects. Direct linker argv came from its saved Clang driver dry run; only the read-only build tree's dependency side-file output was omitted, and the same explicit `--icf=safe --print-icf-sections` was added on both sides. The first attempt failed because a `.d` output path was read-only; its log is retained. The corrected pair linked successfully in bwrap against the same inputs and local root. `--icf=none` was linked once as a bounded value reference. No RPM was built, so RPM delta is **N/A**.

| Same object graph | ICF none | Original EHABI candidate | Corrected EHABI guard |
|---|---:|---:|---:|
| ELF bytes | 189,545,024 | 188,771,544 | 189,124,960 |
| `.text` bytes | 6,109,360 | 5,757,076 | 6,028,208 |
| `.ARM.exidx` bytes | 237,736 | 200,128 | 227,376 |
| `.ARM.extab` bytes | 683,944 | 357,672 | 357,672 |
| `.data.rel.ro` bytes | 650,404 | 631,804 | 650,384 |
| Removed ICF sections | 0 | 30,180 | 26,608 |

The guard costs 353,416 B ELF and 271,132 B `.text` relative to the old candidate, but **retains 420,064 B ELF and 81,152 B `.text` reduction** versus ICF none on this one object graph. PT_LOAD file byte sum grows 353,416 B relative to old candidate. SONAME/DT_NEEDED and normalized exported symbols match between the two safe links; no executable stack, W+X LOAD or TEXTREL emerged. `llvm-readelf --unwind` parsed all three outputs; Generic entry counts are 8,330 for no-ICF and corrected versus 6,792 for the old candidate. This supports the guard's conservative effect, but does not prove every EHABI execution path.

One 5 ms process-tree RSS sampling pass measured parent/corrected peaks about 902/901 MB, and wall time about 0.63/0.49 s. Shared pages can be double-counted, peaks can be missed, and these single cached links are **resource observations, not performance regression evidence**. Full numbers and hashes: `relink-summary.json`, `relink/unwind-summary.json`, `relink/*/result.json`, `relink/*/sampled-resources.json`. Linked ELFs, LLD binaries and full unwind dumps remain local because they are large; their hashes are preserved.

## Gate and next action

**Conditional GO to focused component-level exception tests and formal code review of the two-part patch.** Before Safe ICF default integration, run the corrected patch on the exact formal branch, resolve/annotate the two inherited standard test failures, test real C++ handler/LSDA unwind paths on ARM, and repeat a 1.6.0 same-version component relink. Do not infer current-image or runtime PSS benefit from this 1.5.11 object experiment. No business executable or device was run here.
