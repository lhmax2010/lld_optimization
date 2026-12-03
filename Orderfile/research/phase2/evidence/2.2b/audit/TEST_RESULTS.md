# Phase 2.2b test results

| Test | Status | Evidence |
|---|---|---|
| G0 | PASS | Locked sources, tool identity and profile/name bytes before assembly |
| Temporal | PASS | Native decode, truncation, cap, order sensitivity, two replays each |
| Matrix | PASS | Exact layout and comparison controls for A1/A2/E0/E1/F0 |
| V09 residual | PASS | E0/E1 matched rank preserved; actual residual pair moved with CDSort only |
| V10 BP | PASS | F0 real 3 section/12B startup aggregate. Empty trace gives A1 bytes; absent profile and conflicting text graph rejected |
| Size and branch | PASS | All five gates, zero thunk. Retained input Thumb relocation and direct final branches verified |
| Repeat link | PASS | All three ELF/map/stdout/stderr hashes agree within each primary group |
| ARM32 Temporal runtime | BLOCKED | Static compiler/root checks only, compiler-rt archive missing in inspected resource dir |
| BP membership replay or product | OUT_OF_SCOPE | No replay or product-level acceptance run |
