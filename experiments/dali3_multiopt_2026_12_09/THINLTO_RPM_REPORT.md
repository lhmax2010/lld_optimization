# Dali3 adaptor 3.0.0 ThinLTO RPM A/B

**BUILD PASS · BACKEND PASS · SIZE MIXED · STRICT_ABI_IDENTITY FAIL · SECURITY PASS · EHABI_FORMAT PASS · EHABI_SEMANTICS UNKNOWN · FUNCTION/RUNTIME NOT_TESTED.** Direct component enablement: **NO-GO pending ABI and functional review**.

The frozen Baseline RPM was reused without rebuilding. The Candidate changes only `packaging/dali-adaptor.spec`: appends `-flto=thin` to C/C++ compile and link flags, `--thinlto-jobs=1` to the LLD invocation, and configures `llvm-nm`. Original `-Os`, SIMD, sections, GC, visibility and the remaining links are retained. Both sides used the same 459 installed dependency NEVRAs (list SHA-256 `e3bc993c792091e73be6862c827a9160663ba68e5209d76642d018d9753d3a60`) and the same Clang/LLD binaries (SHA-256 `a4503090eb8ae65bf9a26778cfb38d962b2ce719c79ed5385a888940835cf92a` / `393980111aab7ab071b65c2671b755cd25b3206602612a3fc9c98a4039a62b98`). The GBS root uses the matched Dec 3 Base/Unified repositories. Source content is unchanged.

Actual process traces show `-flto=thin` on all 454 project compiles; their last optimization flag remains `-Os`. After removing only the Candidate's ThinLTO flag, **454/454 compiler argv match**. A bounded scan of the resulting build directory found 462 LLVM bitcode objects (magic `4243c0de`) and no native `.o`. The core library was linked by `/usr/bin/ld.lld` with `--thinlto-jobs=1`; its 662-argument process argv is retained privately, with normalized SHA-256 `83817376f314288ed517bd9158f42989f34073d91b6e7a2fdc45e67fe658da6f`. Bitcode inputs to that link and its native ARM ELF output establish that the LLD ThinLTO backend executed. This is a package-level backend check, not proof of any particular cross-module optimization.

| Metric | Baseline | ThinLTO | Delta | Change |
|---|---:|---:|---:|---:|
| Main RPM bytes | 911,608 | 942,696 | +31,088 | +3.41% |
| Core ELF bytes | 2,205,408 | 2,035,000 | -170,408 | -7.73% |
| Core `.text` bytes | 1,223,776 | 1,180,940 | -42,836 | -3.50% |
| Core PT_LOAD file bytes | 2,203,892 | 2,033,484 | -170,408 | -7.73% |
| Core PT_LOAD virtual 4 KiB pages | 544 | 502 | -42 | -7.72% |
| Core `.ARM.exidx` bytes | 66,800 | 48,192 | -18,608 | -27.86% |
| Core `.dynsym` bytes | 67,552 | 64,064 | -3,488 | -5.16% |
| Core `.dynstr` bytes | 225,383 | 190,005 | -35,378 | -15.70% |
| Core `.rel.dyn` bytes | 50,248 | 43,624 | -6,624 | -13.18% |
| All 10 paired ELF bytes | 3,142,544 | 2,857,276 | -285,268 | -9.08% |
| All 10 paired `.text` bytes | 1,772,304 | 1,656,944 | -115,360 | -6.51% |
| Runtime RPM bytes | 1,366,212 | 1,388,232 | +22,020 | +1.61% |

The main RPM SHA-256 changed from `3e32c3d26ecd13fcf9562cce0e22bb658c8558840bc51e1e7960d14be0a1ce05` to `0b11921123b1448c0804b29c1e7444a7e7699e4a03ccf3721536f8b68501d0c1`. RPM compression, debug content and metadata make the compressed RPM larger despite the smaller runtime ELF. The 42-page PT_LOAD difference is virtual mapping capacity; neither PSS nor runtime performance was measured.

All 10 ELF paths pair and retain SONAME, `DT_NEEDED`, symbol-version requirements, ELF class/machine, GNU_RELRO, PT_LOAD permission pattern, non-executable stack and absence of W+X/TEXTREL regressions. `readelf --unwind` parsed all 10 Candidate ELF, confirming EHABI format only. Strict ABI differs: after ignoring section-index renumbering, **326 weak dynamic exports disappear** across five ELF; no strong export disappears or appears. No ELF within this RPM imports those removed weak names, but external consumers and `dlsym` users remain unexamined. The report keeps this ABI gate failed, even though many removed names appear to be template or vtable related.

GBS finished successfully. The Candidate outer process measured 4:43.95 wall time and 502,276 KiB maximum RSS; Baseline's 10:52.47 and 345,792 KiB include cold build-root initialization. These resource numbers are not a controlled build-resource A/B and the RSS is not aggregate concurrent peak. No component `%check`, ARM runtime, exception or UI/plugin function test was run. The build log contains missing-build-id warnings; their relationship to Baseline is not established here.

Local full evidence remains in `candidates/thinlto/`: RPMs, process trace, linker argv, bitcode object, build log, extracted ELF and ABI records. Build log SHA-256 `afe2cfd2043617e684d10086040014068a777461e479ac0ae8f2c3415512a127`; process trace SHA-256 `022e0f295722367eef87a7b2833dbc9b2c31418a6f4027e0e6f6fe3b53284ef8`. Only redacted analysis is published.

**Next gate:** component owner reviews the 326 lost weak exports against actual consumers, then runs Dali UI/graphics/plugin and C++ exception tests. ThinLTO remains a mandatory default-off platform adaptation; this Dali Candidate is not ready for broad opt-in. Continue the independent Machine Outliner build without mixing flags.
