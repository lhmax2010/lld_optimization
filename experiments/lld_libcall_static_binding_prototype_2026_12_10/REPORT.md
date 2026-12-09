# Local LLD native runtime-libcall archive priority prototype

**T5: PARTIAL; prototype promotion: NO-GO.** The local prototype built and passed the full LLD suite. All 157 saved GStreamer ThinLTO RPM ELF could be replayed exactly with the original linker, and E/P static non-helper ABI/security gates stayed unchanged. The prototype does **not** restore the native package's runtime-helper binding: extracting native archive members creates new transitive `GCC_*` imports. Dali3 ThinLTO relinking is BLOCKED by absent complete bitcode inputs. No RPM, runtime, or performance result was produced.

## Scope and patch identity

- Control E = formal `tizen_base` HEAD `d690b3a182db27ea100b574c5b31c352ffc90aef` + unchanged EHABI correctness patch; LLD SHA-256 `92770139c2888ea02d4619e96a78f7a6fddc70b834b0d2b9aecfc294207170a5`.
- Prototype P = same source and EHABI patch plus only [LLD ELF symbol-resolution patch](lld-native-libcall-priority.patch), SHA-256 `fa278e5f48e70fc8fdb76b238048438b0480b4345c41cfa179218cb565ab1f9e`. P LLD SHA-256 `8f5797b711a5ff9b10581b3e839fdafa5bffe137ed9af464dfeecbc23a1b1c2f`.
- The change checks for bitcode input, a native **archive** Lazy definition, and membership in LLVM's own target runtime-libcall set. It preserves the Lazy definition against a DSO definition; it never eagerly extracts the member. Non-bitcode and non-libcall resolution uses the original path. The patch applies cleanly to E and `git diff --check` passes. No formal patch, platform default, Gerrit branch, or upstream branch was changed.
- The [new ARM lit case](native-libcall-priority.ll), SHA-256 `5978a91b589c214cf9f9e923410066d4763cc789571b13eccfb0914ec69c94df`, covers native archive before/after DSO, absent archive definition, non-libcall shared precedence, and a no-bitcode link.

P was built in a separate NVMe worktree (Release, assertions ON, LLD, ARM/AArch64/X86, `-j4`): **18:52 wall, 2,293,964 KiB max RSS, exit 0**. Full `check-lld -j2` with two lit workers: **2,560 PASS, 624 UNSUPPORTED, 0 FAIL (3,184 discovered)**, 3:25 command wall, 921,872 KiB max RSS, exit 0. E control was 2,559 PASS/624 UNSUPPORTED/0 FAIL; the one additional discovered and passed test is `ELF/lto/native-libcall-priority.ll`. Initial standalone lit attempts stopped before test execution because test helpers `count` and then `not` were not yet built; the full suite built them and executed the new case. No individual focused PASS is claimed.

## Saved GStreamer 1.24.11 link comparison

The existing GBS A/B used 409/409 matching dependency NEVRs. The saved candidate trace and packaged-ELF inventory match **157 unique outputs**. No saved link used ICF. Each serial replay used unchanged objects and linker tokens apart from the output path and a diagnostic `--why-extract` file in both E/P arms:

| Arm | Linker | Identity requirement |
|---|---|---|
| S0 | Original GBS LLD, saved argv | 157/157 output SHA-256 exactly matches saved candidate ELF |
| E | EHABI-fixed control LLD | Same saved link inputs/argv; no prototype |
| P | Prototype LLD | E→P changes only prototype implementation |

All E outputs differed in file SHA from S0 because the linker binary changed; their summed `.text` and PT_LOAD file sizes were identical to S0. E ELF file bytes were 17,256 B higher. Comparisons below therefore use **E→P** for prototype attribution. Full per-ELF data and hashes are in [gstreamer-157-relink.csv](gstreamer-157-relink.csv); [selected raw evidence hashes](raw-evidence-sha256.csv) bind local replay/analysis records.

| Metric, 157 unstripped saved link outputs | E | P | P−E |
|---|---:|---:|---:|
| ELF file bytes | 63,670,460 | 64,047,112 | +376,652 (+0.592%) |
| `.text` bytes | 8,138,928 | 8,253,788 | +114,860 (+1.411%) |
| PT_LOAD file bytes | 13,531,464 | 13,643,476 | +112,012 (+0.828%) |
| `.ARM.exidx` bytes | 167,928 | 168,976 | +1,048 |
| `.dynsym` bytes | 585,088 | 583,536 | −1,552 |
| `.rel.dyn` bytes | 147,984 | 147,984 | 0 |
| `R_ARM_JUMP_SLOT` | 28,231 | 28,134 | −97 |
| Dynamic libgcc helper imports | 632 | 535 | −97 net |

`--why-extract` records **326 native `libgcc.a` member extractions across 113 P outputs**, versus zero in E. P removed 362 previously imported helper occurrences but added 265 others. The largest newly imported groups were `__aeabi_ldiv0@GCC_3.5` (100), `__udivmoddi4@GCC_3.0` (100), and `__aeabi_idiv0@GCC_3.5` (65). These are transitive requirements from selected native helper members that the minimal LLVM runtime-libcall-name guard does not itself prioritize. Thus the dynamic helper import count falls but does not approach the native package's 278 total helper imports. In the pilot DSO, `__aeabi_uidivmod` and other helpers were extracted, while `__udivmoddi4`/divide-by-zero helpers became dynamic imports.

The saved **native Baseline** packaged ELF `.text` sum is 8,248,288 B; original ThinLTO Candidate is 8,138,928 B (−109,360 B), matching the earlier helper-migration audit. P replay `.text` is 8,253,788 B, **+5,500 B (+0.067%) versus native**. This is a useful control, but it is **not a pure cross-module ThinLTO size estimate**: P still has non-native helper binding and the E/P outputs are unstripped replays, while the published RPM sizes come from separate packaging. P RPM size and any runtime speed/memory effect are **NOT_TESTED**. No PSS conclusion follows from these static bytes.

## Compatibility and blocked input

All 157 E/P pairs retained identical non-helper dynamic imports/exports, non-GCC version needs, SONAME, DT_NEEDED, PT_LOAD permission pattern, GNU_STACK flags, RELRO presence, BIND_NOW/TEXTREL/W+X state; `llvm-readelf --unwind` parsed all outputs. The **helper** import and GCC-version ABI changed by design and still needs owner/consumer review. Functional tests, QEMU, true ARM exception behavior and device performance: **NOT_TESTED**. Existing E and P outputs remain isolated; no system library was replaced.

Dali3 ThinLTO candidate trace lists 345 object inputs for its core link, but the current saved build root has a native ELF at a sampled input path; only one standalone sample bitcode object remains in the saved candidate analysis. Complete candidate bitcode and final-link input set cannot be reconstructed without rebuilding, which this task prohibits. **Dali3 P/E relink: BLOCKED**; no fabricated result is included.

## Decision and commands

Do **not** submit or enable this prototype. It confirms that native archive priority is technically possible without eager extraction, while exposing transitive helper dependencies and a slight `.text` increase over the original native build. A future design would need explicit handling and tests for that dependency closure, plus ABI, loader and performance review; the current platform ThinLTO configuration remains default-off and unchanged.

Evidence commands (local paths supplied at execution): `git apply --check lld-native-libcall-priority.patch` against E; `ninja -j4 lld llvm-mc llvm-readelf FileCheck`; `ninja -j2 check-lld`; `python3 relink_libcall_prototype.py --root … --trace … --cwd … --target … --e-lld … --p-lld … --results …`; `python3 analyze_libcall_relink.py … --archive-symbols … --llvm-readelf …`. All 157 replays were serial. Full logs, linker binaries, and ELF outputs stay in local evidence storage; only the patch, lit case, scripts, aggregate results and hashes are published.
