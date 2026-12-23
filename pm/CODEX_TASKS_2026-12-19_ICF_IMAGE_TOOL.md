# Codex task — image-level ICF check tool (I-4a), 2026-12-19

[LLVM/LLD 线]. Host only. The goal is to have the I-4 image checks ready **before** the user's QB pair (arm A llvm `2c661e1c` / arm B llvm `ad5c49d7`) finishes. Published snapshots go offline within about two weeks, so I-4 must run and freeze inputs quickly.

## Facts pre-verified by PM

- Earlier image work and its scripts (reuse them; do not redesign):
  - `LLD_Optimization/experiments/quickbuild_image_validation/p0/scripts/`: `run_inventory.py`, `analyze.py`, `icf_symbol_evidence.py`, `rpm_tables.py`, `coverage_tables.py`, `check_inputs.py`;
  - `.../matched_baseline_1247737/`: `compare_final.py`, `derive_tables.py`, `COMPARABILITY_MATRIX.md`;
  - `LLD_Image_Check/results/2026-12-03-safe-icf-ehabi-fold-audit/`: `icf_ehabi_audit.py`, `icf_ehabi_survivor.py`, README with the expected results;
  - `LLD_Image_Check/results/2026-11-30-qb-1243000-analysis/scripts/probe-packed.py`: accelerator payload / packed LLD identity.
- Local regression inputs (November, 03-only vs matched baseline):
  - images `p0/downloads/tizen-unified-toolchain_20261202.093331_*` (Safe ICF 1246356) and `matched_baseline_1247737/downloads/tizen-unified-toolchain_20261203.094314_*` (baseline 1247737);
  - LWE debuginfo in `p0/debug/` and `matched_baseline_1247737/debug/`.
- Expected November results to reproduce:
  - `COMPARABILITY_MATRIX.md`: 2,838 paired ELF, 1,983 byte-identical, 855 changed, 561 with smaller `.text`;
  - 12-03 README: LWE 994 fold groups / 6,863 names, 959 SAME / 35 DIFFERENT, 0 differing generic-personality groups.

## Steps

1. **One tool.** Create `tools/icf_image_check/` (Python 3 stdlib plus llvm-readelf/llvm-objdump). It takes two image tarballs (A, B), optional per-arm debuginfo RPM directories, and optional per-arm Base repo URLs. It writes:
   - `pairs.csv`: path-paired ELF with SHA, file / `.text` / `.ARM.extab` / `.ARM.exidx` / PT_LOAD bytes, and package;
   - `package-summary.csv` and `image-summary.json`: totals, plus byte-identical / changed / smaller-`.text` counts;
   - `folds.csv`: for every changed ELF with debuginfo on both arms, the fold groups (names that share one address in B but not in A);
   - `ehabi-audit.csv`: per group SAME / DIFFERENT / UNPARSEABLE with the reason, using the 12-03 signature method (CANTUNWIND / inline opcodes / extab with personality and parsed LSDA);
   - `linker-identity.json`: when Base URLs are given, the packed `ld.lld` in each arm's `clang-accel-x86_64-armv7l` traced to that arm's x86_64 llvm RPM, with the llvm RPM VCS.
   Reuse the existing scripts' logic. Where an old script hard-codes LWE or paths, generalize it.
2. **Debuginfo fetch helper.** Add `fetch_debuginfo.py`. Given a snapshot URL and the changed-ELF list from `pairs.csv`, it downloads only the needed `*-debuginfo` RPMs (read-only public download), records URL + SHA, and stores them under a caller-chosen scratch directory. Dry-run it against a live snapshot (`tizen-unified-toolchain_20261214.135307`): list what would be fetched for 5 sample ELFs without downloading in bulk.
3. **Regression on the November pair.** Run the tool with A = 1247737 and B = 1246356. Gates:
   - pairing and counts equal the COMPARABILITY_MATRIX numbers (2,838 / 1,983 / 855 / 561);
   - the LWE audit equals the 12-03 numbers (994 groups / 6,863 names, 959 SAME / 35 DIFFERENT).
   Any difference is PARTIAL: report the exact rows and the reason. Do not tune the tool to match.
4. **Runbook.** `tools/icf_image_check/README.md`: the exact I-4 command sequence for the new QB pair (download, verify SHA256SUMS, inventory, debuginfo fetch for changed ELF only, fold audit, identity), the disk space needed, and which outputs go to the research repo (summaries only; no images, RPMs or symbol-level private data).

## Rules

Follow `pm/CODEX_TOKEN_RULES.md`. No package build, no QB, no device, no upload, no Gerrit push. Downloads only from public download.tizen.org, read-only, with URL and SHA recorded. Images, RPMs and debuginfo stay on scratch and are not committed. Do not touch Orderfile directories or locks. Do not edit the HQ report, weekly reports, matrix or research summaries. A mismatch stays PARTIAL.

Output: `tools/icf_image_check/`, `experiments/icf_image_check_2026_12_19/i4a-*` (regression comparison, dry-run list, REPORT ≤ 1 page). One commit, push to main. Final report ≤ 6 lines.

## Report back

November regression (pairing counts and LWE audit numbers vs expected); debuginfo dry-run result; tool line count; runbook disk estimate; commit SHA.

## PM audit — I-4a accepted (`b42f0cb`)

Verified `i4a-regression.json`, `i4a-linker-smoke.json` and `i4a-debuginfo-dry-run.json`.

- Image pairing 2,838 / 1,983 / 855 / 561 (0 row differences), from the raw images. Image SHA-256 values match the official manifests.
- LWE common-impl audit: 994 groups / 6,863 names, 959 SAME / 35 DIFFERENT / 0 UNPARSEABLE, generic-personality DIFFERENT 0. Matches the Nov audit.
- A debuglink CRC check correctly rejected the wrong debug RPM (early P0 baseline).
- Debug coverage on the Nov pair: 8/855 changed ELFs, all 8 extra groups SAME. Debug coverage is the tool's limiting factor; for I-4, plan the download from the dry-run (budget 30 GiB+).
- Linker identity: the Nov Bases are offline (404), so that check is BLOCKED, as expected. The smoke check on Base `20261214.053108` (llvm `67192b4e`) matches the packaged linker `.text` with the x86_64 LLVM RPM.
- Tool size 1,124 lines / 7 files. No private paths in tool or evidence.

Accepted. I-4 waits for both QB images (arm A not built; arm B Unified blocked on the enlightenment `%check`, rebuild pending).
