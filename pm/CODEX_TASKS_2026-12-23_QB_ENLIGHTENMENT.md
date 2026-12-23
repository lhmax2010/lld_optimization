# Codex task — enlightenment `%check` failure in ICF v2 QB (E-1), 2026-12-23

[LLVM/LLD 线]. Host GBS only. Find out whether the 47 failing e20 unit tests come from ICF (and from which patch), or from the older sandbox toolchain base. Explain the exact mechanism.

## Facts pre-verified by PM (do not re-derive)

- QB 1264870 (arm B) Unified build log: user copy at `/home/linhao/lss/LLD_Optimization/logs/enlightment.log`. Published copy: `https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261222.074058/builddata/buildlogs/standard/armv7l/failed/enlightenment.buildlog.txt`.
- Package `enlightenment-0.20.0-tz11_5.1.1`; the source is the same in both builds.
- **Arm B:** Base `tizen-base-toolchain_20261219.095110`, whose manifest has `platform/upstream/llvm` = `ad5c49d75026` (sandbox `lld-qb-icf`, ICF v2 stack on `2c661e1c`). Build-root packages: `llvm/clang/libllvm-22.1.8-2.1`, `clang-accel-x86_64-armv7l-0.4-1.3`. `%check`: 1,617 tests, **1,570 passed, 47 failed**, all in the `EProfileCapture`, `EProfileControl`, `ProfileAnalyze`, `EProfileExport`, `EProfileReport`, `EProfileSummary`, `EProfileDump` and `EInfoClientJsonOutput` suites.
  - First failure: `tests/tc-e_profile_capture.cpp:746`, `status.count` is 4, expected 3.
  - Most later failures: `e_profile_*_prepare()` returns false.
- **Official:** `tizen-unified-toolchain_20261214.135307` with Base `20261214.053108` (`llvm 22.1.8-1.7`, accel `0.4-1.2`). The same package passes 1,617/1,617. The log is under `.../tizen-unified-toolchain_20261214.135307/builddata/buildlogs/standard/armv7l/succeeded/enlightenment.buildlog.txt`.
- Arm B differs from official in two ways: (1) ICF on by default with the v2 stack; (2) the LLVM base `2c661e1c` vs `tizen_base`. Arm A (llvm `2c661e1c`, no ICF) has not been published yet.
- The I-1b host LLD builds from llvm-22.1.8-1.8 sources still exist locally: L0 (no ICF patches), L1 (03 only), L2 (03+04+05+05b). `lld/ELF` in `2c661e1c` is identical to tizen_base, and the I-3 linker (git tree `ad5c49d7`) is behavior-identical to L2.

## Steps

1. **Reproduce.** Build enlightenment with GBS through the normal flow, against the arm B repos (Base `20261219.095110` + Unified `20261222.074058`). Keep the build root. Gate: the same 47 test names fail. If the failures do not reproduce, or the set differs, **STOP** and report.
2. **Isolate the linker.** From the kept build root, take the recorded link commands of the test binaries and of every DSO/executable they load (from the Meson/Ninja graph). Relink them and rerun `%check`'s test runner in the same build root with each of:
   - (a) the build root's own `ld.lld` plus `--icf=none`;
   - (b) L0;
   - (c) L1;
   - (d) L2.
   Record pass/fail counts and the failing names for each.
   - If (a) and (b) pass and (d) fails, the cause is ICF. Then (c) tells whether it is patch 03 alone or something v2 adds.
   - If (a) and (b) also fail, the cause is not the linker. Go to step 4.
3. **If ICF is the cause: find the fold.**
   - Relink the failing binary with `--print-icf-sections`. Keep only the folds that involve e_profile code or the test code it calls.
   - Bisect if needed: relink with `--keep-unique=<symbol>` for each candidate until exactly one fold explains the first failure (`tc-e_profile_capture.cpp:746`).
   - For that fold, report:
     - the two functions (source file:line);
     - why the program depends on them being distinct (for example a function-pointer or address comparison, a static variable or tag used as an identity key, or a callback table lookup);
     - whether the objects have `.llvm_addrsig` and whether the symbol is listed there.
   - Classify it as one of:
     - **LLD bug**: an address-significant symbol was folded;
     - **source relies on address identity that Safe ICF does not promise**: the symbol is not in addrsig, for example an address taken in assembly, by a linker-script symbol, or by an untracked cast;
     - **something else**: state what.
4. **If the linker is not the cause.** Rebuild enlightenment once against official Base `20261214.053108` plus Unified `20261214.135307`, and confirm 1,617/1,617. Then:
   - relink the arm B objects with the official build root's linker;
   - compile the e_profile objects with each toolchain.
   Use these two checks to decide whether the compiler output differs. Report the narrowest cause you can prove.
5. **Report.** `experiments/qb_enlightenment_2026_12_23/e1-REPORT.md` (≤ 1 page), with:
   - the matrix from steps 2 and 4;
   - the root cause and its evidence;
   - possible fixes with their impact. Examples: an LLD change; a package-level `-Wl,--icf=none` or `--keep-unique`; a source change for the component owner.

   **Do not apply any fix to the sandbox, QB or the package.**

## Rules

Follow `pm/CODEX_TOKEN_RULES.md`. Use GBS only through its normal flow. If a step needs administrator rights, ask the user to run it in a terminal. No QB, no Gerrit push, no device, no upload. Read-only public downloads from download.tizen.org only, with URL and SHA recorded. Build roots and RPMs stay on scratch. Commit only scripts, summaries and the report; no build trees or private paths. Do not touch Orderfile directories or locks. Do not edit the HQ report, weekly reports, matrix or research summaries. A failure stays a failure.

Output: `experiments/qb_enlightenment_2026_12_23/e1-*`. One commit, push to research main. Final report ≤ 6 lines.

## Report back

Reproduction (yes/no, failing count); the relink matrix (a)–(d) pass/fail counts; root cause in one sentence with file:line; classification; recommended fix; commit SHA.
