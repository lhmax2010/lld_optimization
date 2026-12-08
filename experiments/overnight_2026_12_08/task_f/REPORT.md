# Task F — ARMv7 CPU tuning, ABI preserved

**Status:** bounded codegen experiment PASS; broader CPU-tune change **NO-GO** on current evidence.

The existing Tizen ARMv7l flags are `-march=armv7-a -mtune=cortex-a8 -mfpu=neon -mfloat-abi=softfp -mthumb -Os`. With the same LLVM/Clang 22.1.8 isolated root and fixed `tune_sample.c`, only `-mtune` changed between `cortex-a8`, `cortex-a9`, and `cortex-a72`. All three compiled successfully. The assembly SHA-256 is identical for all variants, the complete object SHA-256 is identical (`c78a62a5faf8e0a8c8d5117fbe6a42be02cab1b9ad5e59ec93ab7823b53fed25`), and `.text` is 84 B in each. ELF attributes consistently state ARMv7 Application, Thumb-2 and VFPv3. These loops show **no static codegen benefit**; no package A/B is warranted from them. No device performance claim follows from identical code.

`ARMFeatures.td` distinguishes hardware division in Thumb (`hwdiv`) and ARM (`hwdiv-arm`), and maps the newer ARMv7VE feature set separately. Changing `-march` to ARMv7VE or ARMv8 AArch32, enabling hardware divide, or changing `-mcpu` may alter the required ISA even if this sample happened to be identical. Keep `-march=armv7-a`, softfp ABI and floating-point baseline fixed until the product SoC list, minimum supported core, instruction support and loader compatibility are approved. A CPU-specific `-mtune` experiment would need actual device per-core performance and energy data on representative workloads.

Evidence: `run_tune.py`, `result.json`, three assembly/object pairs, `tune_sample.c`.
