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

---

## PM audit of I-2 (`340f253`) and I-2b

Accepted except the regression gate. 03→04→04a→05→05a→05b apply cleanly; host Clang builds with
no `-Wno-error`; resulting LLD SHA equals the I-1b L2 linker (`09c2918f…`); Dali 14/14 identical.
`check-lld` 2,557 pass / **2 fail** / 625 unsupported: `arm-bl-v6.s` (folded `.text.4`,
`.text.5`) and `arm-thunk-multipass-plt.s` (folded `.text.03`–`.text.07`). Both pass on stock L0
and with `--icf=none`.

PM reading: these tests use symbol-less filler sections to force branch-range thunks. Safe ICF
legitimately folds identical sections that carry no address-significant symbol, so the default
from patch 03 removes the filler and the expected layout disappears. The ICF behavior is correct;
the tests assume the upstream default (ICF off). Any downstream that changes a default must pin
such tests. Mainline (06/07) is unaffected by this because it does not change the default.

### I-2b steps

1. Confirm with `llvm-readelf -s` on the test objects that every folded section has no symbol
   other than mapping symbols (`$a`/`$t`/`$d`) and section symbols. If any folded section carries
   a named symbol, STOP and report it (that would be a real problem in 03).
2. Add `patches/03a-tizen-default-icf-pin-layout-tests.patch`: append `--icf=none` only to the
   `ld.lld` RUN lines of these two tests whose FileCheck expectations depend on the filler layout;
   change nothing else. README order becomes 03 → 03a → 04 → 04a → 05 → 05a → 05b, with one line
   on why.
3. Full `check-lld` again. Gate: 0 failures; discovered/unsupported counts unchanged.

Output: `experiments/icf_v2_package_2026_12_18/i2b-*`, `patches/03a`, README; one commit;
report ≤ 6 lines.

---

## PM audit of I-2b (`16ff7b6`) — ACCEPTED

- Symbol audit: all 7 folded filler sections (`.text.4/.5`, `.text.03–.07`) carry no symbol entries at all (stricter than required); STOP condition not hit. This confirms the 2 I-2 failures were test-layout assumptions, not wrong folds.
- `patches/03a` touches only 5 `ld.lld` RUN lines (arm-bl-v6.s L3/10/16, arm-thunk-multipass-plt.s L3/9), each appending `--icf=none`; full `lld/test` tree diff shows no other change. README order 03→03a→04→04a→05→05a→05b.
- check-lld: 3,184 discovered, 2,559 pass / 0 fail / 625 unsupported (= I-2 2,557 + the 2 fixed); discovered/unsupported unchanged; linker SHA `09c2918f…` = I-1b L2 = I-2.
- Status: Tizen ICF v2 patch set is self-contained (applies, builds with host Clang, check-lld green, dali3-adaptor −219,616 B with 0 wrong folds). Remaining before any adoption: device C++ exception-path test in the next device window. Mainline 06/07 gaps (prerequisite, `d->value==0`, narrowing) stay open, fix only if an upstream report is decided.
