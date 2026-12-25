# U-1 · Attribute the K-1 "unknown linker" ELFs (offline)

Issued 2026-12-24 by the LLVM/LLD PM. Follows K-1 (`f8d1be7`, audit `c1afb99`) and V-0 (audit `fe6c0ec`).

## Goal

K-1 left 339 of 2,838 ELFs in the official headed armv7l image 20261214.135307 with linker class `unknown`. They hold **103.2 MB** of ELF bytes and about **2.90 MB** of RELR potential. Give each one a proven linker so that two numbers become real:
- the coverage of our LLD by count and by bytes (K-1: 77.3% / 51.6%);
- the share of RELR potential that our Guarded RELR would reach.

## Inputs (PM verified, 2026-12-24)

- Per-ELF evidence: `/home/linhao/lss/LLD_Image_Check/results/2026-12-23-link-gap-census/elf-evidence.csv`. The rows with `linker_class=unknown` are the scope.
  - The `fingerprint` column gives:
    - 296 `LLD-like PT_LOAD and PT_GNU_RELRO`;
    - 22 `BFD-like …`;
    - 17 blank;
    - 4 `vd_cnt > 1, excludes LLD 22.1.8`.
  - `linker_method` is `unresolved` for all 339.
- Sources: 61 source packages. 261 ELFs come from Base `tizen-base-toolchain_20261214.053108`, 78 from Unified `tizen-unified-toolchain_20261214.135307`. Each row has `rpm_url` and `log_url`.
- Debuginfo repos (HTTP 200 on 2026-12-24):
  - `https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Toolchain/tizen-base-toolchain_20261214.053108/repos/standard/debug/`
  - `https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261214.135307/repos/standard/debug/`
- K-1 pinned scratch (image, partitions, RPMs, logs): `/home/linhao/lss/LLD_Optimization/experiments/link_gap_census_2026_12_23/scratch`. Reuse it read-only; `REPLAY.md` in the results dir says how.
- RELR potential by source package, from the CSV:

  | Package | RELR potential |
  |---|---:|
  | lightweight-web-engine | 1,238,688 |
  | org.tizen.tts-engine-default | 842,924 |
  | openssl3 | 241,620 |
  | openssl1.1 | 77,200 |
  | util-linux | 61,960 (119 ELFs) |
  | dali3-toolkit | 55,152 |
  | dali3 | 48,144 |
  | stt-engine | 43,644 |
  | dali3-adaptor | 31,448 |
  | sqlite | 30,516 |

## Already known (do not redo)

- The linker-identity method that works: the `.comment` of the matching `.debug` file in the debuginfo RPM, matched by build-id. Examples:
  - `Linker: LLD 22.1.8` is our LLD;
  - `Linker: LLD 22.0.0 (…efe9a8c954)` is the Chromium vendor LLD.
  - This is how `TARGET-LINKER-EVIDENCE.tsv` and W-1 resolved them.
- I-1b showed that dali3-adaptor and dali3-toolkit are linked by our LLD, so these "unknown" rows are expected to come out as ours.
- **Reconciliation item.** The CSV sum of `relr_potential_bytes` over the unknown rows is **2,903,004 B**, but the K-1 audit text says 2,913,504 B, a gap of 10,500 B. Explain which one is right; do not edit the K-1 files.

## Steps

1. **Debuginfo evidence.** For each of the 61 source packages:
   - get the debuginfo RPM(s) from the matching repo and match every scoped ELF by build-id. Stream the RPM, keep only the `.debug` files needed, and delete the rest after reading.
   - Read `.comment` (and the DWARF producer if `.comment` has no linker line).
   - Record per ELF: build-id match yes/no, the linker string, the compiler string, the debuginfo URL and its SHA.
   - Any package whose debuginfo RPM is over 1 GB: skip it in this step and say so.
2. **Build-log evidence for what step 1 leaves unresolved.**
   - From `log_url`, find the link command or toolchain choice for that ELF: `-fuse-ld=`, `LD=`, `CC=`, a spec override, a CMake/meson linker setting, or a prebuilt `.so` copied from the source tarball, for example vendor engine blobs in tts/stt/vc engines.
   - Give file:line in the log, or the spec line from the SRPM if you open one (stream only the spec).
3. **Classify every one of the 339** as one of: `ours-LLD-22.1.8`, `GNU-ld`, `prebuilt-blob` (with the source path), `other-LLD` (with the version), or `still-unknown` (with the reason).
   - The proof must be the debuginfo marker or a log/spec line. Layout fingerprints alone do not count.
4. **Recompute against K-1.**
   - The coverage table (count and bytes) for the whole 2,838-ELF image with the new classes.
   - The RELR potential split: how much of the 2.90 MB sits in `ours-LLD` and would get RELR from Guarded RELR, and how much needs another owner (GNU-ld packages, prebuilt blobs).
   - The top packages in each group.
   - Resolve the 2,903,004 / 2,913,504 B gap.
5. **Write `u1-REPORT.md`, at most 1 page.** It must give:
   - the method;
   - the class table (count, ELF bytes, RELR bytes);
   - the corrected coverage (old K-1 vs new);
   - the RELR split with top packages;
   - the reconciliation result;
   - the `still-unknown` list.

## Rules

- Follow `pm/CODEX_TOKEN_RULES.md`. The final reply is at most 6 lines.
- Offline only:
  - read-only downloads from download.tizen.org, recording each URL and SHA;
  - no GBS build, QB, device, Gerrit push or upload.
- **The root disk `/` is full.** Put large files only under `/home/linhao/lss/scratch/unknown-linker-u1/`, and stream and delete debuginfo after reading. Do not write into `/tmp`.
- Per AGENTS.md, keep the per-ELF CSV and replay notes in `/home/linhao/lss/LLD_Image_Check/results/2026-12-24-unknown-linker/`. That repo stays local; do not push it.
- In the research repo, commit only scripts, CSV/JSON summaries and the report, under `experiments/unknown_linker_2026_12_24/u1-*`.
- Do not touch:
  - K-1 files or this task file;
  - Orderfile directories or locks;
  - the HQ report, weekly report, matrix or research summaries.
- Report a FAIL as FAIL.
- One commit, then push.
