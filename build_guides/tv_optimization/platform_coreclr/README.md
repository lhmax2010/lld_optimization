# CoreCLR / CLR JIT RPi4 development

The RPi4 headed Baseline 1247737 pins CoreCLR 10.0.10-0 to Unified source commit `e47fb9089139ad9a99b80282424fa21636ce535f`. Existing RELR/ICF image deltas and G0 mappings are RPi4 historical evidence. TV contains the same component family at a different version; current builds need not use TV private source.

Freeze the RPi4 source/spec/config, dependency lock, actual Clang/LLD and final build argv, then reuse a matching Baseline or build one shared Baseline. Independent Candidate names: `thinlto`, `outliner`, `global_function_merging`, `wpd`, `hardware_divide`, `visibility`, `dso_dependency`. Preserve exported symbols, public native archives, managed ABI, EHABI and exception behavior. WPD requires a proved closed-world hierarchy; visibility/DSO changes require consumer closure. The Guide does not claim runtime performance or TV product gains; a fixed managed startup/JIT workload and later stable RPi4 test are required.

**Current gate:** Final target link argv, response files, dependency lock and Baseline tool hashes must be captured before any Candidate. `-Oz` is excluded from all active variants. The saved image build logs alone do not establish an executable single-variable A/B recipe; see [bounded input audit](../../../experiments/chromium_coreclr_input_audit_2026_12_09/REPORT.md).
