# Phase 2.2a test results

| ID | Result | Scope |
|---|---|---|
| V01/V09 | PASS | real native matched layout and CDSort precedence |
| V04/V05 | PASS | real GC-discarded and ICF alias diagnoses for this fixture |
| V07 | PASS | real ARM ET_REL graph, no-graph control; ThinLTO backend remains out of scope |
| V08/V11 | PASS | real same/cross-output and cross-ISD, canonical, GC, zero and self |
| V12 | PASS | real range/interworking branches, separate below/at/above/nonexec threshold controls |
| REPRO | PASS | three measured primary copies have identical ELF and map hashes per variant |
| Other variant-specific BLOCKED | BLOCKED | V04 COMDAT/extraction, V06, V07 ThinLTO/RELA/CREL, V10 Temporal BP and product adoption |
