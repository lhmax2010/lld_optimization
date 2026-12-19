# I-2: make the ICF patch set self-contained (no package build, no device)

## PM audit of I-1b (`814aa94`, `3e509a0`, `143c2c5`) — ACCEPTED

- Reproducibility difference = class A: `dali/public-api/dali-adaptor-version.cpp:31` embeds
  `__DATE__`/`__TIME__` (`ADAPTOR_BUILD_DATE`); with the timestamps removed `.rodata` matches.
- Gates: new Baseline 9/9 other ELF identical to published; L0 replays 14/14 links byte-identical.
- L2 (03+04+05+05b) vs Baseline (official LLD, ICF off), 14 links, unstripped:
  ELF / PT_LOAD file bytes −219,616 B; `.text` −115,232, `.ARM.extab` −91,072, `.ARM.exidx` −13,072.
  Top: `libdali3-adaptor.so` −154,656, GLES −33,824, Vulkan −28,816.
- Fold audit: L2 2,311 folds, DIFFERENT=0, UNPARSEABLE=0, 14/14 unwind tables parse.
  L1 (03 only, no EHABI fix) has **36 wrong merges** → 03 must never ship without 04/05.
- Strict ELF ABI 14/14 PASS; H1 exception test program PASS with L2.
- QEMU RTLD_NOW 7/10 on **both** arms, identical failures → pre-existing component issue
  (feedback plugin lacks `DT_NEEDED` on `libfeedback.so.0`; application-normal and
  gl-window-addon import symbols that are LOCAL HIDDEN in the main library). Owner item.
- RPM delta NOT_TESTED (acceptable: PT_LOAD bytes are the shipped bytes after strip).

**Two defects in our own patch set found by I-1b (must fix before any device test):**
1. `patches/05` assumes a prerequisite check (first `R_ARM_PREL31` `d->value` and zero implicit
   addend) that exists in the H1 source but not in `patches/04`. Codex supplied it as
   `experiments/icf_v2_package_2026_12_18/i1b-h1-exidx-prerequisite.patch`.
2. `ICF.cpp` from 05 has a narrowing conversion of `r_offset` in the ELF64 template instance;
   host Clang rejects it by default (I-1b used `-Wno-error=c++11-narrowing` for that file only).

## Steps

1. Add `patches/04a-ehabi-icf-exidx-prerequisite.patch` (the I-1b prerequisite, unchanged) and
   `patches/05a-ehabi-icf-v2-narrowing-fix.patch` (explicit cast only; no behavior change).
   Update `patches/README.md`: Tizen LLVM order 03 → 04 → 04a → 05 → 05a → 05b, with one line on why.
2. Apply the full order with `git apply --check` then `git apply` to the `llvm-22.1.8-1.8` source
   used in I-1b; build `lld` with the host Clang **without** any `-Wno-error` override.
   Gate: `ICF.cpp` and the ICF tests equal the I-1b L2 tree except the cast line.
3. Run full `check-lld` on this build. Gate: 0 failures.
4. Replay the 14 dali3-adaptor final links with this linker. Gate: outputs byte-identical to the
   I-1b L2 outputs (proves the cast changes nothing).
5. Read-only: check whether the mainline ports `patches/06` + `07` already contain the
   prerequisite and the narrowing issue; report only.

Output: `experiments/icf_v2_package_2026_12_18/i2-*`, `patches/04a`, `patches/05a`, README;
one commit; report ≤ 8 lines.
