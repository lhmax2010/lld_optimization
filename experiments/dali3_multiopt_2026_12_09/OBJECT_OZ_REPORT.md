# Dali3 adaptor C++ -Oz: real object A/B

**OBJECT_BUILD PASS; LINKED/RPM/ABI/FUNCTION/RUNTIME NOT_TESTED.** This replays the same saved `bridge-accessible.cpp.o` Clang invocation as the Outliner object experiment. The original argv has two `-Os` flags; only the final spec-supplied `-Os` is changed to `-Oz`, matching the prepared package Candidate. Source, dependencies, compiler binary and every other flag remain fixed. The Baseline replay matches the original object in every section except the command-line record for its changed output path.

| Metric | Baseline replay | `-Oz` | Difference |
|---|---:|---:|---:|
| Object bytes | 5,989,060 | 4,830,864 | -1,158,196 (-19.34%) |
| Executable section bytes | 161,116 | 108,934 | -52,182 (-32.39%) |
| Allocated section bytes | 247,572 | 197,028 | -50,544 (-20.42%) |
| `.ARM.exidx*` bytes | 6,176 | 11,160 | +4,984 (+80.70%) |
| Per-function `.text.*` / `.ARM.exidx.*` sections | 772 / 772 | 1,395 / 1,395 | +623 / +623 |

The large code reduction is real for this compilation unit, and the extra unwind entries are also real. The greater number of function sections is consistent with less inlining under `-Oz`, but the precise optimizer decisions and linked net effect remain unverified. The Candidate has no `OUTLINED_FUNCTION_*` symbols, so this result does not silently include Machine Outliner. Object bytes include debug information and cannot be treated as RPM or resident-memory savings. The increased EHABI surface requires exception and consumer checks after linking.

Reproduction: `python3 experiments/dali3_multiopt_2026_12_09/object_oz/run.py` with the retained Baseline GBS root and trace. Full argv, logs and objects remain in the local workspace. `object_oz/results.json` contains hashes and sizes. No device was accessed.
