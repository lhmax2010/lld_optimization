# Dali3 adaptor 3.0.0 C++ `-Oz` RPM A/B

**BUILD PASS · SIZE PASS · STRICT_ABI_IDENTITY FAIL · SECURITY PASS · EHABI_FORMAT PASS · EHABI_SEMANTICS UNKNOWN · FUNCTION/RUNTIME NOT_TESTED.** Direct product enablement: **NO-GO pending ABI and exception review**.

The frozen Baseline RPM was reused without rebuilding. Candidate source is its Git child with only `packaging/dali-adaptor.spec` changed: the spec's final C++ `-Os` becomes `-Oz`; C flags remain `-Os`. Both GBS builds used the Dec 3 matched repositories, the same 459 installed dependency NEVRAs (list SHA-256 `e3bc993c792091e73be6862c827a9160663ba68e5209d76642d018d9753d3a60`), Clang SHA-256 `a4503090eb8ae65bf9a26778cfb38d962b2ce719c79ed5385a888940835cf92a`, and ARM LLD SHA-256 `393980111aab7ab071b65c2671b755cd25b3206602612a3fc9c98a4039a62b98`. The same source content and package configuration were retained; Candidate spec SHA-256 is `a244f61a0eb09b2f5e8798c5bb920955eac7525a70cb4ae1d19dbd79ddf6a0f8`.

Actual `execve` evidence shows 454 paired Dali3 object compiles. After reversing only the expected `-Os`→`-Oz` difference, **454/454 compiler argv match**. The final optimization flag is `-Oz` for 448 C++ compiles and `-Os` for 6 other compiles. The core library was linked by `/usr/bin/ld.lld`; its complete private argv has 656 arguments and SHA-256 `3beda94527938a15b01d1c9f175e7e2e3834f83ffea173c0484ccbc7f38df444` in the normalized evidence record. No ThinLTO or Machine Outliner Candidate flag was added.

| Metric | Baseline | Candidate | Delta | Change |
|---|---:|---:|---:|---:|
| Main RPM bytes | 911,608 | 810,128 | -101,480 | -11.13% |
| Core ELF bytes | 2,205,408 | 1,983,468 | -221,940 | -10.06% |
| Core `.text` bytes | 1,223,776 | 976,196 | -247,580 | -20.23% |
| Core PT_LOAD file bytes | 2,203,892 | 1,981,948 | -221,944 | -10.07% |
| Core PT_LOAD virtual 4 KiB pages | 544 | 490 | -54 | -9.93% |
| Core `.ARM.exidx` bytes | 66,800 | 92,464 | +25,664 | +38.42% |
| Core `.dynsym` bytes | 67,552 | 70,304 | +2,752 | +4.07% |
| Core `.dynstr` bytes | 225,383 | 244,172 | +18,789 | +8.34% |
| Core `.rel.dyn` bytes | 50,248 | 50,848 | +600 | +1.19% |
| All 10 paired ELF bytes | 3,142,544 | 2,928,452 | -214,092 | -6.81% |
| All 10 paired `.text` bytes | 1,772,304 | 1,482,872 | -289,432 | -16.33% |
| All 10 paired `.ARM.exidx` bytes | 94,456 | 138,856 | +44,400 | +47.01% |
| Runtime RPM bytes | 1,141,848 | 1,031,880 | -109,968 | -9.63% |

The main RPM SHA-256 changed from `3e32c3d26ecd13fcf9562cce0e22bb658c8558840bc51e1e7960d14be0a1ce05` to `d725cb84142f028ee1057d7d105f7b71964a85b02e2bedf1900d5559c9383bb0`. Final ELF savings are smaller than `.text` savings because EHABI and dynamic metadata grew; the Vulkan DSO itself grew 7,864 bytes. The 54-page PT_LOAD change measures static virtual mapping capacity, not resident pages or PSS. These are package-file measurements, not PSS or performance results.

All 10 ELF paths pair and retain their SONAME, ELF class/machine, PT_LOAD permission pattern, GNU_RELRO presence, non-executable stack and absence of W+X/TEXTREL regressions. `readelf --unwind` parsed all 10 Candidate ELF without an error. That checks format only; exception-handler semantics remain unverified. Dynamic ABI is **not identical**: 11 weak exports disappeared and 324 weak exports appeared across seven ELF; no strong export changed. Three DSOs gained a `GLIBCXX_3.4.21` requirement, and the download API plugin lost `DT_NEEDED libbundle.so.0`. None of the removed weak exports is imported by another ELF in this package, but external consumers and constructor dependencies have not been checked. These differences block a broad ABI pass.

GBS completed successfully; no `%check` section or component functional test was run. The Candidate `time -v` outer command measured 5:18.46 wall time and 337,188 KiB maximum RSS. The Baseline outer command measured 10:52.47 and 345,792 KiB, but it initialized a cold 459-package root; the resource difference is **not attributable to `-Oz`** and the reported RSS is not aggregate concurrent build peak.

Private workspace evidence: full build log SHA-256 `9e9ec08d57f5727d5e01cebe43ad20568a2d223b260c0d1ee7ea016b7718a3d9`; complete `execve` trace SHA-256 `320af6ce66fe8a31feb69b813525c253b94488ae31ca7e15af534a2bb4d5c701`. RPMs, exact argv, all ELF records, ABI differences and EHABI format results remain in the local `candidates/oz_cpp/` directory. No device, QuickBuild or image was used.

**Next gate:** review the 11 removed weak exports, 324 added weak exports, three new GLIBCXX requirements, and lost `libbundle` dependency against actual consumers; then execute Dali UI/graphics/plugin functions and C++ exception paths. Keep this Candidate for that review. Continue the independent ThinLTO and Outliner builds without mixing their flags.
