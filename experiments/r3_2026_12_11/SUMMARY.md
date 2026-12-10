# R3 offline batch summary

All work used saved RPi4 Tizen evidence. RT2 remained paused. No device, GBS, QuickBuild, Gerrit or upstream action was taken. The research repository was fast-forwarded to PM commit `ffd0f8c` before work began. Each completed task was committed and pushed separately.

| Task | Status / evidence | Key result | Not tested or remaining gate | Commit |
|---|---|---|---|---|
| RT1 saved runtime-memory attribution | **PARTIAL**; E3 smaps, E2 exploratory A/B, E1 hypotheses | 51-process median PSS 270,484 KiB; ELF mappings 131,210 KiB PSS, including 44,276 KiB Private Dirty; exact static SHA 5/20 Top 20 | Most dirty-page causes UNKNOWN; system A/B attribution inconclusive; RT2 paused | `63c9507` |
| O1 helper `DT_NEEDED` order | **PASS**; E3 | 157/157 exact R0; late R1 injection kept ordered dependencies 157/157, with identical `.text`, PT_LOAD and helper-import effect to saved D6b | Package-scoped late injection and ARM runtime paths | `a108a7a` |
| O2 EHABI-aware ICF v2 | **PASS** local static prototype; E4 | 169/169 exact R0, 169 v2 relinks; 3,167/3,167 folded input pairs SAME, 592 extab pairs; Dali3 recovered 98.953% of original `.text` saving versus repaired 60.500%; focused lit 3/3 | Full check-lld, ARM exception runtime, package/image ABI and product validation | `95dc455` |
| O3 unwind census | **PARTIAL**; E1 | 2,837/2,837 rootfs ELF hashes; 22,856,722 B exidx+extab. Strict no-marker pool 180,320 B; looser no-strong-marker pool 3,087,024 B | No proof of pure C or safe removal; package A/B and unwind consumers | `77b446b` |
| O4 foreign-namespace exports | **PARTIAL**; E1 | 30/30 exact ELF hashes; 8,580 suspect exports in 8 ELF; 1,708,513 B dynsym/name proxy, 638,740 B whole GNU-hash-section ceiling | Static archive origin, plugin/dlsym consumers, R0-exact relink and ABI | `67cef35` |

These accounting scopes are separate. Static ELF section bytes, dynamic-symbol metadata proxies and saved smaps PSS must **not** be added or treated as one realized saving. O2's static relink result is not the corrected-image or ARM exception-path result. O3/O4 are opportunity screens, not shipped size or memory optimization.

## PM-owned document suggestions

- Technical matrix: mark the O2 extab-aware ICF branch as a locally validated correctness prototype with 98.953% Dali3 original `.text` saving retention; retain product runtime and standard-regression gates.
- Delivery matrix: record O1's order-preserving late helper insertion as an exact-input result, and note that a supported package/toolchain injection point remains unimplemented.
- HQ draft: retain RT1's measured memory split with explicit image/SHA mismatch caveats. List O3/O4 only as static screening pools, with no PSS or image saving claim. Do not present any R3 result as TV product measurement.

Task reports: [RT1](../runtime_memory_levers_2026_12_11/REPORT.md), [O1](../shared_runtime_helpers_2026_12_10/DT_NEEDED_ORDER.md), [O2](../ehabi_icf_v2_2026_12_11/REPORT.md), [O3](../unwind_table_census_2026_12_11/REPORT.md), [O4](../dynsym_static_leak_2026_12_11/REPORT.md).
