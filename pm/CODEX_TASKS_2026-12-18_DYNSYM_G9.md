# G-9: nnstreamer TFLite filter dynsym A/B (last build of the rollout)

## PM audit of G-8 (`c75ef2d`, `a5d53b3`, `839afe8`)

Accepted.
- nnstreamer BUILD, one leaf only: `/usr/lib/nnstreamer/filters/libnnstreamer_filter_tensorflow2-lite.so`
  (published SHA `8f455e2d…`, proxy 937,594 B of 954,594 B for 17 leaves). Subplugins are
  opened with `G_MODULE_BIND_LOCAL` and registered by constructor
  (`tensor_filter_tensorflow_lite.cc:307`); no dedicated symbol lookup; keep
  `g_module_check_init` / `g_module_unload` if present. 345 deps, 0 missing providers;
  edgetpu is disabled on ARMv7l by the spec. Functional tests exist in `nnstreamer-unittests`.
- eventsystem NOT_BUILD (only metadata leaf, proxy 0 B). dali3-extension NOT_BUILD
  (61,415 B, no device-free functional entry). PM agrees: too little value for a build.

After G-9 the dynsym rollout closes; PM writes the method summary.

## Steps

1. Inputs: extend the frozen local repo with the 345-package closure, read-only from
   Unified `20261214.135307` / Base `20261214.053108`; record URL + SHA; freeze.
2. Baseline, 1 build, unmodified: every ELF of the runtime RPMs built by this spec on
   ARMv7l byte-identical to the published RPMs; capture linker execve and Clang/LLD SHA
   (this is the Tizen-LLD provenance gate). One environment fix before `%build`;
   mismatch → list differing ELFs/sections and STOP.
3. Candidate, 1 build, spec-only: after Meson generates Ninja, append
   `-Wl,--version-script=<map> -Wl,--undefined-version` to the single TFLite filter
   link edge. Whitelist = `g_module_check_init`/`g_module_unload` if defined + D-2/D-11/D-13
   rules (names imported by image or in-package consumers incl. unittests; multi-defined
   non-function symbols; non-function names also defined by outside DSOs, including
   `libtensorflow2-lite`, inference-engine-tflite and other nnstreamer DSOs).
   Argv audit: only that link differs; all other ELFs byte-identical to Baseline.
4. Static: size A/B for the filter (ELF and the 5 sections), runtime RPM delta, strict ABI,
   strong undefined 100% resolvable, constructor still present (`.init_array` entry count
   unchanged).
5. QEMU 8.2.2 private binary, both arms, each arm's own `nnstreamer-unittests`:
   run `unittest_tizen_tensorflow2_lite`, `unittest_tizen_tensorflow2_lite-set` and
   `unittest_filter_tensorflow2_lite` with the same models, inputs and nnstreamer config
   pointing at that arm's filter; prove the loaded filter path + SHA per arm (maps or
   loader trace). Gate: the passing test set is identical on both arms and covers at least
   one fixed-model inference; any test failing only on Candidate = FAIL; tests failing on
   both arms are listed with reason (thread/delegate/hardware cases separately).
   2 repeats.

Output: `experiments/dynsym_rollout_g9_2026_12_18/`; commit + push after each step;
report ≤ 15 lines.

---

## PM audit of G-9 (2026-12-18, `6aa7573`): ACCEPTED

Verified from `baseline-elf.csv` (104/104 identical), `size-ab.csv`, `qemu-cases.csv`
(124 PASS rows; the pass set is the same 31 cases in all 4 side×repeat runs; 5 fixed-model
inference + 1 XNNPACK 4-thread case) and `qemu-trials.csv` (12/12 loader mapping PASS;
Baseline filter `8f455e2d…`, Candidate `6f54b6c9…`). Filter ELF −1,182,300 B (−14.34%),
runtime RPM −190,688 B (−8.37%). Rollout closed; see `DYNSYM_ROLLOUT_SUMMARY_2026-12-18.md`.
