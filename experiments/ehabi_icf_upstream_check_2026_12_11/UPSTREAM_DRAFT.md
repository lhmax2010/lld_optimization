# Draft only — do not file or submit

## Proposed title

`[lld][ELF][ARM] ICF can fold identical code with different EHABI exception handlers`

## Problem

On ARM ELF32, two `.text` input sections may contain identical instructions while their associated `.ARM.exidx` entries reference different `.ARM.extab` entries. Those extab entries can carry different personalities, typeinfo relocations, handlers, or LSDA payloads. ICF's code-byte and ordinary relocation comparison is insufficient if this associated unwind metadata is not included in section equivalence. Folding the two code sections makes both function names resolve to one address and can select the wrong exception handler.

## Reproducer

The self-contained synthetic C++ and C callback sources are in `reproducer/`. Compile both for ARMv7 ELF with exceptions, function sections, and the same target sysroot. Link the same objects with `ld.lld --icf=safe --print-icf-sections`; use the target loader/libc under `qemu-arm -cpu cortex-a9 -L <sysroot> <probe>`. A toolchain-specific Clang `-###` final link argv can be supplied to `run_main_probe.py`; it replays the original and candidate linkers and checks the original artifact SHA before comparisons. No product source or device is required.

Expected catch output: `CATCH=11,22 SAME=33,33 CALLBACK=44`, exit 0. On fixed upstream main commit `3acf22533a7a15b46e50497da72d27ef2c868ff4`, observed `CATCH=11,11 SAME=33,33 CALLBACK=44`, exit 89; `catch_int` and `catch_long` share an address. The same test also covers a forced unwind via `pthread_cancel` and a `std::terminate` path.

Five synthetic negative pairs in `reproducer/arm-icf-ehabi-negative.s` cover different typeinfo relocation targets, personality targets, LSDA bytes, a nonzero exidx implicit addend, and `SHT_RELA` exidx relocations. Both `--icf=safe` and `--icf=all` fold all five pairs on this unpatched main build. The associated input mutator and address checker are included. Equal CANTUNWIND and equal inline descriptors remain valid folding cases; unsupported exidx/extab forms should stay unique until equivalence is proved.

## Candidate fix and tests

`main-formal-port.patch` adds conservative EHABI signature checks to ICF eligibility/equivalence. `main-v2-port.patch` additionally compares supported `.ARM.extab` contents and relocation semantics, preserving more legal folds, and adds the negative lit test. Both are local research patches; maintainers should review their EHABI assumptions, symbol equivalence, and performance before considering upstream use. The full `check-lld` suite passed with either port (2,648 passed, 0 failed, 668 unsupported), and the synthetic QEMU catch path returned the expected result. This is functional emulation evidence, not target-device approval.
