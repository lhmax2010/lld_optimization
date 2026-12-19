# Codex task — dynsym allowlist tool (Y-1), 2026-12-19

[LLVM/LLD 线]. Research phase, host only. Counts toward the 12-25 weekly.

## Goal

Turn the five per-package map generators (gRPC D-13, G-3, G-4, G-6, G-9) into **one reusable tool** that regenerates all **46 published maps byte-identically** from recorded inputs plus one small per-package config. Done when a reviewer can run one command per package and get `sha256sum -c patches/dynsym-maps/SHA256SUMS`-equivalent identity for every map.

## Facts the PM has pre-verified (do not re-derive)

- Published maps: `patches/dynsym-maps/{grpc,inference-engine-tflite,nnfw/{cpu,ruy,train},nnstreamer,webapi-plugins}` — 46 maps, SHA list in `patches/dynsym-maps/SHA256SUMS`, sources in `inputs.csv`.
- gRPC: the file is named `d10-allowlist.map` only because spec Source4 uses that name; its content is the **D-13** map (= `experiments/grpc_dynsym_preflight_2026_12_11/d13-allowlist.map`, SHA prefix `530ddfe2`). Reproduce the D-13 rule set, not D-10.
- Existing generators (read these, do not re-design the rules):
  - gRPC: `experiments/grpc_dynsym_preflight_2026_12_11/d13_preflight.py`, `regenerate_d10_allowlist.py`, `pm_allowlist.py`
  - inference-engine-tflite: `experiments/dynsym_rollout_g3_2026_12_17/source_closure.py`, `make_candidate.py`
  - nnfw: `experiments/dynsym_rollout_g4_2026_12_17/closure.py`, `render_candidate.py`
  - webapi-plugins: `experiments/dynsym_rollout_g6_2026_12_17/ninja_leaf_edges.py`, `render_candidate.py`
  - nnstreamer: `experiments/dynsym_rollout_g9_2026_12_18/prepare_candidate.py`
- Rules (from `DYNSYM_ROLLOUT_SUMMARY_2026-12-18.md` §1): global = entry names (loader `dlsym`/`g_module_symbol`) ∪ D-2 image imports ∪ D-11 in-package build-time consumer imports ∪ D-13 non-function symbols defined in >1 DSO or also outside the package; everything else `local: *`.
- The private inputs (Baseline build roots, image extraction roots) live on this host outside the repo; their locations are in your earlier run notes, not in the repo.

## Steps

0. **Input inventory (no build).** For each of the 5 packages list which recorded inputs each existing generator reads (Baseline build root / ELF set, image consumer extraction, frozen snapshot RPMs, ninja graph, entry-name evidence) and whether each still exists locally with the recorded SHA. If a Baseline build root is gone, check whether the needed files can be re-extracted from the already frozen local RPM repos (`frozen-inputs.csv`) without a rebuild. **STOP** and report the missing items if any package would need a GBS rebuild — do not rebuild in Y-1.
1. **One tool.** Create `tools/dynsym_allowlist/dynsym_allowlist.py` (Python 3 stdlib + `llvm-readelf`/`llvm-nm` only):
   - inputs: `--config <pkg>.json`, `--baseline-root`, `--image-root` (and `--ninja` where the package needs it), `--out <dir>`;
   - per-package config `tools/dynsym_allowlist/configs/<pkg>.json` holds only: target DSO list, entry names **with source file:line evidence**, D-11 consumer selection, and rule switches; no hand-written symbol lists other than entry names;
   - output: the map file(s) in the exact published format, plus `summary.json` with per-rule counts (entry / D-2 / D-11 / D-13 / total global / local) per target.
   Reuse logic from the existing generators; where two generators implement the same rule differently, keep both behaviors behind a named config switch and note it — do not change any published result.
2. **Regenerate and compare.** Run the tool for all 5 packages; compare all 46 outputs against `SHA256SUMS`. Gate: **46/46 byte-identical**. For any mismatch, report the package, target, and the exact added/removed names with the rule that produced them; do not edit configs to force a match by listing names.
3. **Determinism.** Run the whole set a second time into a fresh directory; outputs must be identical to run 1. Record tool SHA, `llvm-readelf` path + SHA, and input SHAs in `summary.json`.
4. **Docs.** `tools/dynsym_allowlist/README.md`: one command per package, what each rule keeps, how to add a new package (config fields), and the known limits (SDK libs out of scope; loader entry names must be enumerable). Add one line to `patches/README.md` pointing to the tool.

## Rules

Follow `pm/CODEX_TOKEN_RULES.md`. No package build, no device, no upload. Do not commit private host paths, image contents, or RPMs; commit only scripts, configs, symbol-name-free summaries, and the comparison result. Do not touch Orderfile directories or locks. Do not edit the HQ report, weekly reports, matrix, or `DYNSYM_ROLLOUT_SUMMARY`. A mismatch stays a mismatch (PARTIAL), never rewritten as PASS.

Output: `tools/dynsym_allowlist/`, `experiments/dynsym_tool_2026_12_19/y1-*` (inventory, comparison CSV, determinism check, REPORT ≤ 1 page). One commit, push to main. Final report ≤ 6 lines.

## Report back

Step 0 inventory verdict (all inputs present / re-extracted / STOP list); 46-map comparison result (identical count, mismatches by package); determinism result; tool line count and config count; commit SHA.
