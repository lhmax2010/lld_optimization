# G-6: webapi-plugins (common profile) dynsym A/B on 40 leaf plugins

PM audit of G-5 (`f683696`, `6d04208`, `fb33d77`), checked against `closure.json`,
`dso-graph.csv`, `graph-estimate-summary.json`, `baseline-admission.json`:
- Loader closure PASS: Chromium (`xwalk_extension.cc:472`), LWE (`Extension.cpp:95`),
  WRT Node (`xwalk_extension_node.cc:560`) and in-package `desc_gentool.cc:198` look up
  only `XW_Initialize`.
- Graph: 40 LEAF, 2 DT_NEEDED providers, 3 Chromium RTLD_GLOBAL preloads
  (`libtizen.so` and two others); the 5 non-leaf DSOs stay untouched.
- Proxy 1,188,737 B (`.dynstr` 976,217). Top: bluetooth 348,863; calendar 99,263; ml 59,489.
- Injection: spec-only post-GYP edit of the generated Ninja link edges.
- Inputs: same NEVR/VCS on Unified `20261214.135307` / Base `20261214.053108`; 637/637
  deps resolve, 0 missing providers. Baseline byte identity NOT_TESTED.
Accepted. Build approved under the rules below.

## Steps

1. Inputs: extend the frozen local repo with the extra RPMs needed for the 637-package
   closure, read-only from the two snapshots above; record URL + SHA; freeze; build only
   from the local repo after that.
2. Baseline, 1 build, unmodified. Gates: every ELF of the common-profile runtime RPM
   byte-identical to the published RPM; capture linker execve + Clang/LLD binary SHA;
   archive `desc_gentool` input/output (generated metadata). One environment fix allowed
   before `%build`. Mismatch → report the differing ELFs/sections and STOP.
3. Candidate, 1 build. Spec-only: after GYP, append
   `-Wl,--version-script=<per-leaf map> -Wl,--undefined-version` to the 40 leaf link
   edges in `leaf-targets.txt` only. Whitelist per leaf = `XW_Initialize` + D-2/D-11/D-13
   rules (names imported by any image or in-package consumer; multi-defined non-function
   symbols; non-function names also defined by any outside DSO, including the 5 protected
   DSOs, Chromium, LWE, WRT Node). Single-variable argv audit: only those 40 links differ;
   the 5 non-leaf DSOs and other ELFs byte-identical to Baseline.
4. Static checks: per-DSO size A/B (ELF, .dynsym, .dynstr, .gnu.hash, .text, .rodata),
   totals, runtime RPM delta; strict ABI as G-3; `XW_Initialize` global in all 40;
   each leaf's strong undefined symbols resolve 100% from its DT_NEEDED closure plus
   the 3 global preloads (list any that would need the loader process itself; equal
   lists on both arms required). Generated `desc_gentool` output byte-identical
   between arms (this is the in-build functional gate).
5. QEMU 8.2.2 private binary, both arms, 2 repeats: preload the 3 protected DSOs with
   `RTLD_NOW|RTLD_GLOBAL` as Chromium does, then dlopen each of the 40 leaves with
   `RTLD_NOW` and dlsym `XW_Initialize`. Then run the arm's own `desc_gentool` over all
   45 modules; outputs byte-identical between arms and repeats. Do not write an XW host
   stub; if `desc_gentool` cannot run under QEMU on both arms, record the reason and stop
   that step (NOT_TESTED).

Output: `experiments/dynsym_rollout_g6_2026_12_17/`; commit + push after each step;
report ≤ 15 lines.
