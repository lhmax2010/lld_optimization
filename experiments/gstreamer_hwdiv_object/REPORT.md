# GStreamer Core ARM Hardware Divide: one-object build result

Status: **OBJECT_BUILD PASS; PACKAGE/RUNTIME NOT_TESTED**. This is a bounded compile experiment, not a package or system optimization result.

The input is `gstutils.c.o` from the existing GStreamer 1.24.11 Baseline GBS build. The original Clang invocation targets ARMv7-A Thumb-2 with `-Os`, `-mtune=cortex-a8`, NEON, and softfp. The Candidate changes one compile argument: `-mhwdiv=thumb`. Both invocations use the same Clang binary (SHA-256 `a4503090eb8ae65bf9a26778cfb38d962b2ce719c79ed5385a888940835cf92a`) and saved source/dependency root.

The Baseline replay differs from the original object only in `.GCC.command.line`, which records the changed output location. Every other section, including code, relocations and EHABI, has matching content. The raw replay and Candidate objects remain in the local experiment directory.

| Metric | Baseline replay | `-mhwdiv=thumb` | Change |
|---|---:|---:|---:|
| Object bytes | 260,648 | 259,412 | -1,236 (-0.47%) |
| Executable section bytes | 25,958 | 25,840 | -118 (-0.45%) |
| Allocated section bytes | 33,377 | 33,259 | -118 (-0.35%) |
| ARM exidx bytes | 824 | 824 | 0 |
| 32-bit `__aeabi_{i,ui}div{,mod}` relocations | 39 | 0 | -39 |
| 64-bit `__aeabi_{,u}ldivmod` relocations | 12 | 12 | 0 |

The Candidate removes 32-bit divide-helper calls in this object. An earlier probe with `-mhwdiv=arm` left all 32-bit helper relocations unchanged because this compile uses Thumb-2; it is not counted as a successful Candidate. No executable or RPM was built, and no CPU, latency, ABI or functional result was measured. Hardware divide requires a confirmed target CPU/ISA contract before package use; the original Cortex-A8 tuning flag alone does not establish that contract. **Do not enable globally.**

Reproduction: `python3 experiments/gstreamer_hwdiv_object/run.py` with the existing GStreamer GBS root and saved baseline execve trace. The script stops if Baseline replay changes any section other than `.GCC.command.line`. Raw measurements and hashes are in `results.json` (object files and full argv remain local).
