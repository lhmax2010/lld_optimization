# R5 offline batch — results and review suggestions

Research `main` was pulled fast-forward before work and contained `07218e0ae89fd6614be3235200e924c2b21f0300`. The batch was entirely offline. No device, GBS, QuickBuild, Gerrit, upstream push, system install, or product toolchain replacement occurred. Heavy Clang build and raw disassembly stayed on local NVMe scratch. Public commits contain only experiment scripts, summaries, selected CSV, patch and hashes. No HQ or matrix file was changed.

| Task | Status | Evidence | Key result | Remaining gate | Public commit |
|---|---|---|---|---|---|
| C1 — Clang shared libgcc helper option | **PARTIAL** | E3 five exact links; E2 Driver suite | Opt-in Clang 22.1.8 driver builds; five saved commands give 5/5 exact R0 SHA and 5/5 Candidate SHA equal O1 R1. Full Driver: baseline 1,191 pass / 36 fail / 174 unsupported, Candidate 1,192 pass / 36 fail / 174 unsupported; **zero new failures**. | Full supported-toolchain lit green, broader package ABI/runtime review. | `473ec62` |
| M1 — relocation-written pages | **PARTIAL** | E1 image census; E3 limited saved G0 match | 2,837/2,837 exact ELF SHA; 9,697 eager relocation-target page incidences, of which 3,326 are relative-only. G0 identity match is only 7 ELF. | More same-image G0 identities before memory attribution. | `8c174f6`, evidence cleanup `1a52029` |
| B1 — GStreamer `-Bsymbolic-functions` | **PARTIAL** | E3 exact relinks | 157/157 R0 exact; only CUDA library changes. 157 unstripped linked ELF total **-5,592 B**, `.text` **-36 B**, `.rel.plt` **-632 B**; **zero** relocation-target pages removed. 79 exported self-references lose interposition. | CUDA owner review; no package A/B recommended on current evidence. | `4c80a85` |
| A1 — ARM mode and residual sections | **PARTIAL** | E1 exact ELF census; E2 bounded build logs | 2,837/2,837 exact SHA; A32 exported FUNC size proxy 41,424,468 B. Non-ALLOC payload 5,444,042 B; section tables 3,217,200 B. | Full instruction-mode map and source/build attribution unavailable; no ARM-to-Thumb claim. | `304ff15` |
| D1 — cross-DSO duplicate proof | **PARTIAL** | E1 bytes; E2 symbolized disassembly | TFLite pair: 1,665 exact-body FUNC, **438,088 B** unioned per DSO; 4,097 further FUNC have same symbolized PC targets after address normalization, combined union **2,462,288 B** per DSO. gRPC pair: 954 exact FUNC, **20,720 B**. | 2,524 TFLite and 11,792 gRPC same-name bodies unresolved; TFLite vendored source identity unknown. | `57ef582` |

## Accounting and gate interpretation

The C1 patch's first attempt inserted the helper group twice because the Linux driver calls `AddLibgcc` twice. The final patch inserts it once before the first `-lgcc`. The local baseline Clang default linker was explicitly aligned with the saved Tizen LLD default before the accepted baseline suite and five-command replay. C1's baseline and Candidate Driver failures are the same named tests; this is **not** a clean formal regression result. B1 measures unstripped exact relinks, not compressed RPM or product memory. M1 counts writable *virtual* relocation-target pages, not measured PSS. A1 exported FUNC sizes are a proxy, not all A32 instructions. D1's address-normalized disassembly is weaker than complete semantic equivalence. Different task byte and page accounting domains are not additive.

## Proposed PM matrix, delivery matrix and HQ draft edits

1. List C1 as a local opt-in Clang prototype with five byte-exact target relinks and no new Driver failures; leave formal platform delivery gated on a full supported-toolchain lit run and package/runtime checks.
2. Keep M1/A1 as static opportunity censuses. Do not translate their page or section totals into System PSS or image savings.
3. Put `-Bsymbolic-functions` for this GStreamer build on hold: the 5,592-byte link-only gain is small, no target page is removed, and CUDA wrapper interposition changes.
4. Replace D7's TFLite same-name size proxy with D1's distinct byte-exact and address-normalized evidence. Request owner confirmation of bundled source revision before proposing a shared library. Do not claim a measured image reduction.
