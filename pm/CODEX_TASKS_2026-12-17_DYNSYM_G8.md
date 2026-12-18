# G-8: read-only preflight of nnstreamer, eventsystem, dali3-extension Web Engine plugin

## PM audit of G-7 (`c5b4c84`)

Accepted as a ranking, not as admission. Strict admission 0/0 is a PM spec flaw:
Tizen-LLD provenance cannot be proven read-only (the `LLD 22.1.8` marker is the same
state webapi-plugins had in G-5; G-6 proved it from the Baseline linker execve).
Provenance therefore moves to the Baseline gate of each later build, as in G-6.

Findings: 405 DSOs / 89 source packages screened; 50 DSOs / 6 packages ≥ 50,000 B,
proxy 1,742,071 B. Top: nnstreamer 19 DSOs 1,009,539 B; openusd 268,073 (SDK, deferred);
eventsystem 2 DSOs 194,500 (`ESD_GET_MODULE`); singleo 104,977 (loader UNKNOWN, skip);
dali3-extension 5 DSOs 99,210 (Web Engine plugin, 4 names confirmed).
Remaining dynsym potential after this batch is small; PM plans to close the rollout
after G-8/G-9 and write the method summary.

## Steps (read-only; G-5 structure, per package)

1. Lookup closure across the whole source tree of each loader (not one file):
   - nnstreamer: every `dlsym`/`g_module_symbol` in nnstreamer and in GStreamer core
     plugin loading (`gst_plugin_desc`, `gst_plugin_<name>_get_desc`), subplugin
     constructor registration in `nnstreamer_subplugin.c`; classify each of the 19 DSOs
     as GStreamer plugin, subplugin (constructor-registered), or other.
   - eventsystem: `module_runner.cc` (`ESD_GET_MODULE`) plus the package-manager
     metadata plugin's loader.
   - dali3-extension: `web-engine-impl.cpp` names for the Chromium Web Engine plugin;
     loaders and names for the other 4 DSOs, or mark them out of scope.
   PASS per DSO only if all names are fixed and enumerable.
2. Graph: leaf vs DT_NEEDED provider vs globally preloaded; non-leaf DSOs stay untouched.
3. Injection: where each leaf's final link flags come from (meson/cmake/etc.);
   spec-only feasibility for adding the map to leaf links only.
4. Estimate per leaf with whitelist = lookup names + D-2/D-11/D-13 rules; totals.
5. Baseline admission: live snapshot pair with the same NEVR/VCS (prefer Unified
   `20261214.135307` / Base `20261214.053108`); BuildRequires resolution with missing
   providers listed (G-2 flagged `pkgconfig(edgetpu)` for nnstreamer); whether missing
   providers only gate subpackages outside the leaf set.
6. Functional test available without a device: existing in-package tests or tools
   that load each leaf (e.g. nnstreamer unittests, `gst-inspect`-style probing),
   runnable under QEMU 8.2.2 on both arms; NOT_AVAILABLE otherwise.
7. Per package: BUILD (leaf list + functional gate) or NOT_BUILD (reason).

Output: `experiments/dynsym_rollout_g8_2026_12_17/` (one subdirectory per package +
`REPORT.md`); one commit per package; report ≤ 12 lines.
