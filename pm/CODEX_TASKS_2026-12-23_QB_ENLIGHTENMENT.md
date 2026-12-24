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

## PM audit — E-1 (`3c997ec`)

Verified against `e1-reproduction.json`, `e1-log-baseline.json`, `e1-freeze-summary.json`, `e1-frozen-inputs.csv` (265 rows).

- Gate FAIL is genuine. The local GBS build used the B-arm inputs: 265/265 dependency NVRs match the public log, the SRPM SHA is `d655b064…`, and llvm VCS is `ad5c49d7`. The accel `/emul/usr/bin/lld` linked `enlightenment-tests` (55 execs) without an explicit `--icf`, so the default Safe ICF from the v2 stack was active. Result: 1,617/1,617 pass.
- PM finding from the logs: of the 47 QB failures, only **1** is primary. `EProfileCapture.CoalescesConsecutiveNoopSpansUntilActiveOrFreeze` fails at `tc-e_profile_capture.cpp:746` (count 4 vs 3). Its `ASSERT` returns before `e_profile_capture_clear()`, so the capture session stays open. Every later `e_profile_*_prepare()` in the same process then returns false, which accounts for the other 46 failures.
- The test uses an injected deterministic clock (`TcProfileClock` → `e_profile_clock_set`, 1 ns auto-step), so wall time alone cannot change the count. An extra 4th record is consistent with a concurrent span producer or state left over from an earlier test. On the QB worker that test took 13 ms, against 7 ms for its neighbours. The two QB runs ran on different worker hosts (`ip-192-168-56-57` vs `-118`) with the same `-j8`.
- Conclusion: there is no evidence that ICF v2 deterministically breaks enlightenment. The QB failure is a single, environment-dependent test failure plus its cascade. The root cause is not proven.

Decision:
1. The user re-runs only enlightenment in QB 1264870 (rebuild the failed package). If it passes, record it as an intermittent component test, not an LLD issue, and continue the arm B image.
2. Only if it fails again: E-2 (stress-run the retained `enlightenment-tests` with `--gtest_filter=EProfile*` under CPU load, with the default link and with `--icf=none`, then find the 4th record's producer). Not issued now.

## E-1b — QB 1266117 Expansion Error (PM pre-check done)

User QB 1266117: Partial, Ref. Snapshot, Unified ref `tizen-unified-toolchain_20261214.135307` (074058 not selectable), Base `tizen-base-toolchain_20261219.095110`, package `platform/upstream/enlightenment@f0718da8`. Published as `tizen-unified-toolchain_20261223.120505`.

PM verified (public data):
- `build.xml` base_id = Base 20261219.095110; manifest enlightenment = `f0718da8`.
- `builddata/buildlogs/standard/{armv7l,aarch64,x86_64}/summary.xml` = `status="F" reason="Expansion Error"`. No per-package log is published.
- The enlightenment RPM in 120505 has the same SHA as 1214 (`435e4d99…`), so it was copied from the reference and not built.
- Repomd for both repos returns 200 under `/snapshots` and `/RBS`.
- Base 1219 vs Base 1214 (armv7l+noarch): 620/620 names, 0 version differences, 257 release-only differences.
- No Unified 1214 package has an `EQ` versioned require on a Base capability that Base 1219 fails to satisfy.
- The QB page needs a login, so the real error text is not available.

Steps:
1. Reuse the E-1 GBS setup (same SRPM `d655b064…`, same build.conf method), but use the 1266117 repositories: Base 20261219.095110 + Unified 20261214.135307. Build `enlightenment` for armv7l with the normal `gbs build`.
2. If dependency expansion fails, record the exact error lines and name each missing or ambiguous capability. For each one, show which packages provide it, with NVR, in Base 1219, Base 1214, Unified 1214 and Unified 1222. Explain why 1264870 (Full Unified on Base 1219) and official 1214 did not hit it.
3. If expansion succeeds locally, let the build run through `%check`, record pass/fail counts, then do the same dependency-expansion-only step for aarch64 and x86_64. If those also succeed, state that the QB failure is not reproducible from public repos. List what differs in QB Partial mode that can be read from public data, e.g. `build.xml`, repo list, project config / build.conf in 120505 vs 1214 vs 1222.
4. Write `e1b-REPORT.md` (≤ 1 page): error text, cause, and the concrete QB field values the user should use next. Choose one: (a) Partial with corrected inputs, or (b) a Full Unified rebuild on Base 1219, which also yields the arm B image and a second `%check` sample. Apply no fix and start no QB.

Rules: as E-1. Output `experiments/qb_enlightenment_2026_12_23/e1b-*`. One commit, push to research main. Final report ≤ 6 lines.

Report back: expansion reproduced yes/no (arches); error line(s); cause; local `%check` counts if built; recommended QB settings (a/b with field values); commit SHA.

## PM audit — E-1b (`cc203da`), accepted; line parked

Verified the `e1b-check.json`, `e1b-other-arches.json`, `e1b-partial-public.json` and `e1b-preflight.json` files.

- **Expansion.** Local expansion of the 1266117 combination succeeds: armv7l 265, aarch64 265, x86_64 266 dependencies, with 0 errors. The `build.conf` is byte-identical across 120505, 1214 and 1222 (`28ccdd64…`). The QB Partial expansion error is not reproducible from public repos, and its cause is UNKNOWN (QB-side).
- **armv7l build.** It built with the B toolchain (llvm/clang `22.1.8-2.1`, accel `0.4-1.3`) on official Unified deps. The installed set matches the frozen 265 NVRs. `%check` 1,617 pass / 0 fail.
- **Tally.** Local builds with the arm B toolchain pass 2/2 (E-1 with B deps, E-1b with official deps). The single QB failure (1 primary failure + 46 cascade) stays unexplained, with no evidence that ICF is involved.
- **Status.** Parked per user (12-23). When image validation resumes, use (b): Unified Full on Base `20261219.095110`, Ref `20261214.135307`, keeping enlightenment `f0718da8`.
