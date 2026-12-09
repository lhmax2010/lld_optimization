# Dali3 adaptor 3.0.0 Machine Outliner RPM A/B

**BUILD PASS · OUTLINING PASS · ELF_SIZE PASS · RPM_SIZE FAIL · STATIC_ABI PASS · SECURITY PASS · EHABI_FORMAT PASS · EHABI_SEMANTICS UNKNOWN · FUNCTION/RUNTIME NOT_TESTED.** Broad enablement: **NO-GO**; retain only as a targeted candidate pending exception and workload tests.

The frozen Baseline RPM was reused. The independent Candidate changes only `packaging/dali-adaptor.spec`, appending `-moutline` to C/C++ flags. The last optimization flag remains `-Os`; no ThinLTO, `-Oz` or new linker optimization was added. Both sides have the same 459 installed dependency NEVRAs (list SHA-256 `e3bc993c792091e73be6862c827a9160663ba68e5209d76642d018d9753d3a60`), Clang SHA-256 `a4503090eb8ae65bf9a26778cfb38d962b2ce719c79ed5385a888940835cf92a`, and ARM LLD SHA-256 `393980111aab7ab071b65c2671b755cd25b3206602612a3fc9c98a4039a62b98`. Matched Dec 3 Base/Unified GBS repositories and source content were held fixed.

Actual process traces show `-moutline` on all 454 project compiles. Removing that flag makes **454/454 paired compiler argv identical** to Baseline. The sampled C++ object contains **180 `OUTLINED_FUNCTION_` helper symbols** and 356 ARM Thumb call/jump relocations to these helpers, proving code generation. The core DSO was linked by `/usr/bin/ld.lld`; its 656-argument argv has normalized SHA-256 `3beda94527938a15b01d1c9f175e7e2e3834f83ffea173c0484ccbc7f38df444`, identical to the Baseline link command because the change is compile-only.

| Metric | Baseline | Outliner | Delta | Change |
|---|---:|---:|---:|---:|
| Main RPM bytes | 911,608 | 928,428 | +16,820 | +1.85% |
| Core ELF bytes | 2,205,408 | 2,180,160 | -25,248 | -1.14% |
| Core `.text` bytes | 1,223,776 | 1,193,268 | -30,508 | -2.49% |
| Core PT_LOAD file bytes | 2,203,892 | 2,178,644 | -25,248 | -1.15% |
| Core PT_LOAD virtual 4 KiB pages | 544 | 538 | -6 | -1.10% |
| Core `.ARM.exidx` bytes | 66,800 | 68,824 | +2,024 | +3.03% |
| Core `.ARM.extab` bytes | 175,684 | 178,920 | +3,236 | +1.84% |
| All 10 paired ELF bytes | 3,142,544 | 3,111,792 | -30,752 | -0.98% |
| All 10 paired `.text` bytes | 1,772,304 | 1,733,184 | -39,120 | -2.21% |
| Runtime RPM bytes | 1,366,212 | 1,387,080 | +20,868 | +1.53% |

Two small DSOs gained 16 and 32 ELF bytes, respectively. Core `.dynsym`, `.dynstr`, `.rel.dyn`, `.rodata` and `.data.rel.ro` sizes were unchanged. The main RPM SHA-256 changed from `3e32c3d26ecd13fcf9562cce0e22bb658c8558840bc51e1e7960d14be0a1ce05` to `ff22b1fb0f01b42ffb25c366a80bee88ab8ddd667e4c966be9caf35bbe0a64df`. Compressed RPM growth outweighs the small ELF saving for this package. Static PT_LOAD page counts do not measure resident code or PSS.

All 10 ELF paths pair, with the same SONAME, `DT_NEEDED`, dynamic exported symbols (name/type/binding/visibility), version requirements, ELF class/machine, PT_LOAD permissions, GNU_RELRO, non-executable stack and no new W+X/TEXTREL. `readelf --unwind` parsed all 10 Candidate ELF, but **EHABI semantic equivalence is not proven**: the new helpers add unwind entries and exception-handler paths need execution. No component `%check`, ARM device, functional UI/graphics/plugin or C++ exception test was run.

GBS finished successfully. Candidate outer wall time was 4:02.69 and maximum single-process RSS 344,132 KiB. Baseline's 10:52.47 included cold root initialization, so those figures are not a controlled build-resource A/B; neither figure is aggregate concurrent peak. Missing-build-id warnings occurred in this build, without a demonstrated Candidate-specific regression.

Local full evidence remains in `candidates/outliner/`: RPMs, process trace, exact argv, build log, sample object and extracted ELF records. Build log SHA-256 `367698bc4d3d81407dc8f3268ff1c3a9b517ed4b4b0e7b53e65211834e1e9706`; process trace SHA-256 `b86d29924c5b8c527a6bf7224345d42e1fbd001c4f59d9fa5429518c2641def4`. Only redacted analysis is published.

**Decision:** preserve the Candidate for targeted Dali UI/graphics, C++ exception and ARM performance review. Do not turn on `-moutline` broadly: the main RPM grows, and code residency, call overhead and exception semantics have not been measured.
