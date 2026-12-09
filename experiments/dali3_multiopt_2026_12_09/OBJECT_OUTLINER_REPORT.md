# Dali3 adaptor Machine Outliner: real C++ object A/B

**OBJECT_BUILD PASS; PACKAGE_SIZE, ABI, EHABI SEMANTICS, FUNCTION and RUNTIME NOT_TESTED.** This is a single-object experiment while the full GBS Candidate awaits the required build authentication.

The input is the largest saved object in the rebuilt Dali3 adaptor core target: `bridge-accessible.cpp.o` from the official 3.0.0 source. Its actual Clang `execve` argv was replayed in the same read-only GBS root. The only Candidate compiler option added was `-moutline`. Both sides used Clang 22.1.8 SHA-256 `a4503090eb8ae65bf9a26778cfb38d962b2ce719c79ed5385a888940835cf92a`. The Baseline replay differed from the original object only in `.GCC.command.line`, which records the new output path; all other sections matched byte-for-byte.

| Metric | Baseline replay | `-moutline` | Difference |
|---|---:|---:|---:|
| Object bytes | 5,989,060 | 5,999,180 | +10,120 (+0.17%) |
| Executable section bytes | 161,116 | 159,816 | -1,300 (-0.81%) |
| Allocated section bytes | 247,572 | 247,228 | -344 (-0.14%) |
| `.ARM.exidx*` bytes | 6,176 | 6,896 | +720 (+11.66%) |
| `OUTLINED_FUNCTION_*` local symbols | 0 | 180 | +180 |
| Code relocations to outlined helpers | 0 | 370 | +370 |

The Outliner produced real code deduplication in this object, but EHABI and other allocated data offset most of its code reduction; debug/metadata increase the unlinked object size. The 370 new branch/call relocations and 180 helper unwind entries require linked output and exception-path verification. These numbers cannot be converted to a DSO, RPM, PSS or speed benefit. Default or broad enablement is **not approved** by this object result.

Reproduce with `python3 experiments/dali3_multiopt_2026_12_09/object_outliner/run.py` using the retained local Baseline GBS root and `execve` trace. The script refuses to compare if the original and replayed Baseline differ outside `.GCC.command.line`. Full argv, objects and logs remain in the local workspace; `object_outliner/results.json` records their hashes and measured sizes.
