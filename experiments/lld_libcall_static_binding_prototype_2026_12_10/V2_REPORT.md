# D3: ARM native libgcc archive priority prototype v2

**D3 status: FAIL for promotion; local prototype NO-GO.** P2 compiled, its new and existing ARM lit tests passed, and full LLD regression had no failures. However, the saved GStreamer replay failed the required binding/ABI gates: 2/157 outputs did not match the native Baseline helper-import set, and 110/157 acquired a non-helper `raise@GLIBC_2.4` import relative to E. The P2 `.text` sum exceeded native Baseline by 30,548 B. Do not submit or enable this prototype.

## Scope and evidence identity

- E control: unchanged formal `tizen_base` HEAD `d690b3a182db27ea100b574c5b31c352ffc90aef` plus unchanged EHABI correctness patch; LLD SHA-256 `92770139c2888ea02d4619e96a78f7a6fddc70b834b0d2b9aecfc294207170a5`.
- P2: a separate source/build tree with the same parent and EHABI patch plus only [v2 Symbols.cpp patch and lit case](lld-native-libcall-priority-v2.patch), SHA-256 `fd45d272c72b4e4a91783ab7851bb08c9480026683e2bacaed2dd7b70320eb94`. LLD SHA-256 `9a324ad1a4f43740546b342466e1220d29856a293df06444acff4ce44e291554`.
- The v2 design is deliberately **narrower** than a generic runtime-archive classifier: only ARM native `ObjKind` lazy definitions from an archive whose basename is `libgcc.a`, in a link already containing bitcode, take priority over a same-name DSO definition. Other archives, non-ARM and no-bitcode links retain ordinary resolution. No member is eagerly extracted. This uses the known Tizen GCC runtime archive identity, not a proven general upstream policy. It does not change compiler-rt bitcode archive behavior.
- The saved formal RELR/EHABI patches, E/P trees, platform macro and RPMs were not changed. No Gerrit or upstream submission was made.

The first P2 build stopped at a local `path::filename` namespace typo after most objects compiled. One source-level correction to `sys::path::filename` was made and the **single allowed incremental retry** passed. Initial build: 16:29 wall, 2,293,824 KiB maximum RSS, exit 1; retry: 0:57 wall, 1,140,204 KiB maximum RSS, exit 0. `ninja -j2 check-lld` passed **2,560/2,560 supported tests**, with 624 UNSUPPORTED and 0 FAIL; a second full lit run explicitly limited to two workers had the same **2,560 PASS / 624 UNSUPPORTED / 0 FAIL**. [New transitive-dependency lit case](native-libgcc-transitive.ll) and existing upstream `arm-rtlibcall.ll` both passed in a focused 2/2 run. The initial focused invocation stopped before tests because the build had not yet produced `llvm-config`; this was resolved by the standard check-lld prerequisite build. Selected local log hashes: [evidence manifest](v2-evidence-sha256.csv).

## Exact saved-link replay

The existing T5 S0 original-linker replay was SHA-exact for all 157 GStreamer 1.24.11 ThinLTO outputs, and saved E/P outputs were left untouched. Before each serial P2 link, the current original input and saved E ELF hashes were checked against T5. Every P2 link succeeded. E→P2 changes only the linker implementation; no ICF, RELR, optimization level, input object, dependency or argv policy was altered. [Per-ELF comparison and output hashes](v2-gstreamer-157.csv) bind the result. These are **unstripped saved link outputs**, not rebuilt RPMs.

| Metric, 157 link outputs | Native Baseline exact R0 | E, ThinLTO | Old P | P2 | P2−native | P2−P |
|---|---:|---:|---:|---:|---:|---:|
| ELF bytes | 61,239,604 | 63,670,460 | 64,047,112 | 64,338,840 | +3,099,236 | +291,728 |
| `.text` bytes | 8,248,288 | 8,138,928 | 8,253,788 | 8,278,836 | **+30,548 (+0.370%)** | +25,048 |
| PT_LOAD file bytes | 13,639,036 | 13,531,464 | 13,643,476 | 13,656,200 | **+17,164 (+0.126%)** | +12,724 |
| `.ARM.exidx` bytes | 175,704 | 167,928 | 168,976 | 168,976 | −6,728 | 0 |
| Dynamic libgcc helper imports | 278 | 632 | 535 | 270 | −8 | −265 |

The ELF file-byte delta includes differing debug/build metadata from native versus ThinLTO linking and must not be treated as pure allocated-code cost. PT_LOAD and `.text` are more relevant static measures, but none measures PSS or ARM performance. P2 extracted **536 native `libgcc.a` members across 113 outputs**, versus 326 in old P. Native Baseline and P2 helper import **sets** still differ in two targets: `libgstcuda` has 2 native-only GCC imports; `libgstsoundtouch` has 6 native-only imports. The eight names are listed exactly in [helper mismatch CSV](v2-helper-mismatches.csv). P2 made them static, so the set is not identical to native.

The non-helper gate fails: **110 ELF acquire `raise@GLIBC_2.4` relative to E**, through extracted native libgcc members. The sampled native Baseline already imports `raise`, but the E→P2 single-variable ABI comparison still changes a non-helper import. Non-helper exports, non-GCC symbol-version requirements, SONAME, DT_NEEDED, PT_LOAD permission pattern, GNU_STACK, RELRO, BIND_NOW, TEXTREL, W+X and parsed unwind format remained unchanged across all 157 E/P2 pairs. Functional behavior, ARM exceptions, loader operation, RPM size, PSS and performance remain **NOT_TESTED**.

## Decision

**NO-GO** for review preparation or platform enablement. The narrow archive-priority mechanism resolves much of the dynamic-helper migration, but it cannot satisfy the exact native helper-binding contract and introduces a non-helper import in 110 links. The `.text` counterfactual is slightly larger than native, not a positive size case. T5's Dali3 input gap remains: the complete saved candidate bitcode/final-link set is unavailable without rebuilding, which this task forbids. A future proposal needs an explicit archive-member dependency/ABI contract and must be reevaluated against real saved inputs; no patch expansion was attempted after the observed stopping gate.
