# G-5: webapi-plugins dynsym preflight (read-only, no build)

PM decision 2026-12-17 after G-4b PASS (`ae5a6d1`): dynsym trimming holds on
gRPC, inference-engine-tflite backend and nnfw backends. Next candidate is the
plugin-style package with the largest G-2 proxy: `webapi-plugins`
(profile_common proxy 1,570,491 B, 45 DSOs, G-2 closure "two external loader
candidates; HIGH"). G-2 marked it BLOCKED under the old image-identity gate;
re-evaluate under the new Baseline rule (match a live snapshot's published RPM).

Scope: read-only. No GBS build, no QEMU run, no device.

## Steps

1. Linker identity: for the 45 ELFs in the published RPM of Unified
   `20261214.135307`, confirm they were linked by the Tizen toolchain LLD
   (`.comment`, build-id, `LLD 22.1.8` provenance vs the snapshot's llvm RPM).
   Any vendor/bundled linker → STOP for that DSO.
2. Loader closure: identify every image loader that dlopens these DSOs
   (the 2 G-2 "lookup literal" ELFs). From public source of that loader,
   list the dlopen path pattern and every dlsym name. PASS only if all names
   are enumerable and fixed.
3. Internal graph: split the 45 DSOs into (a) leaf plugins whose only consumer is
   the loader via dlsym, and (b) shared/common libraries with DT_NEEDED consumers
   (inside or outside the package). Category (b) stays untouched this phase.
   For each leaf, list imports it needs from (b) (those stay global in (b)
   automatically, since (b) is unchanged).
4. Link injection: from the SRPM (gyp/ninja), show where each leaf's final link
   flags come from and whether a spec-only change can add
   `-Wl,--version-script=<map> -Wl,--undefined-version` to the leaf links only.
   If impossible without editing upstream build files, say so and STOP.
5. Estimate per leaf: `.dynsym + .dynstr + .gnu.hash` proxy with a whitelist of
   dlsym names + D-2/D-11/D-13 rules; total and top 10.
6. Baseline admission feasibility: which live snapshot pair carries the same
   webapi-plugins NEVR; whether all BuildRequires resolve from public repos
   (list missing providers); expected Baseline-vs-published identity risk.
7. Recommendation: BUILD (with leaf list) or NOT_BUILD (with reason).

Output: `experiments/dynsym_rollout_g5_2026_12_17/` (`linker.csv`, `closure.json`,
`dso-graph.csv`, `injection.md`, `estimate.csv`, `REPORT.md`); one commit per step
group; report ≤ 12 lines.
