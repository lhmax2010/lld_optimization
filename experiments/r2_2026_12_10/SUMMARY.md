# R2 night batch summary — 2026-12-10

The task file was updated by PM during execution to add D6 and D7. D3 had already started under the original D1→D2→D3→D4→D5 order. The actual completion order was **D1, D2, D3, D4, D6, D7, D5**; the added tasks were completed before this final summary. All reports and scripts are in the research repository; large binaries, original linker argv, complete build logs, extracted rootfs and raw per-ELF output remain local. No device, QuickBuild, Gerrit, upstream, system install or config change was used.

| Task | Status | Evidence commit | Key result | Remaining gate |
|---|---|---|---|---|
| D1 EHABI fix cost | PARTIAL, completed by D2 input audit | `20c88bbb585fae1c169bc6b3b68ede74ce5bbe96` | 169 exact-input R3 links; fixed ICF retains 98.10% of prior GStreamer `.text` savings and 60.50% of Dali3 savings; named old-only groups include EHABI differences | D2 classified every printed fold; runtime C++ exception behavior remains NOT_TESTED |
| D2 input EHABI audit | PASS, static | `f1fe3c2fece14a37e8329d01c7afd6bcfffe46c7` | 2,555/2,555 repaired `.text` folds had SAME input EHABI descriptions, 0 UNPARSEABLE; old linker had 77 DIFFERENT folds | Component exception-path and target-device validation before product adoption |
| D3 native libgcc priority v2 | FAIL / NO-GO | `7d57b0d66eabbd354394d3c734b480e97d7c6c24` | Full check-lld 2,560 PASS / 0 FAIL, but 2/157 helper import sets differ from native; 110 ELF gain `raise@GLIBC_2.4` relative to E; `.text` is +30,548 B vs native | No promotion; require explicit archive-member dependency and ABI contract before a new prototype |
| D4 rootfs helper census | PASS, static | `7f901fbb4d560108d954a91a8f95481b50f55329` | 2,837/2,837 rootfs ELF hashes verified; 594 ELF match selected helper code, 735,400 matched bytes; 32-bit division class 409,816 B; zero mutated-pattern hits | ISA, exact relink and runtime tests; one system-data ELF outside rootfs scope |
| D6 shared helper binding | FAIL for required ABI gate; conditional package stage BLOCKED_AUTH | `418cd45ce50ae05391ce47dc7bb26635acee8e81`; admission addendum `d016815` | 157/157 R0 SHA-exact; R1 unstripped ELF −657,040 B, `.text` −137,584 B, PT_LOAD −121,828 B; all 157 already need libgcc_s | 108 ELF lose non-helper `raise@GLIBC_2.4` import; normal GBS administrator entry unavailable unattended; review ABI and GCC versions before any package adoption |
| D7 image size attribution | PASS, static census | `8d1af27f8319dbbec4f8b00f0d4e5685e68c6e8b` | 2,837 rootfs ELF = 636,320,284 B; `.dynsym+.dynstr` = 64,137,961 B; 66 DSO pairs share ≥500 exported symbol names | Consumers, implementations, packaging and byte identity must be proved before any visibility/dedup change |
| D5 summary | PASS | This final summary commit | Status and recommendations consolidated | PM review |

All D4, D6 and D7 static byte pools are **different accounting scopes**. They must not be added or presented as realized image, RPM, PSS or performance gains. No QEMU or ARM runtime measurement was performed in this batch.

## Suggested edits for PM-owned documents — do not apply automatically

### TECH_MATRIX_15.md

- Safe ICF / ARM EHABI: add post-fix real-component evidence: 2,555/2,555 repaired folds SAME at input EHABI level; old LLD 77 DIFFERENT; note retained `.text` savings differ markedly by component (GStreamer 98.10%, Dali3 60.50%). Keep runtime exception-path gate open.
- Runtime helper shared binding: add as **research candidate with ABI gate FAIL**, not an enabled optimization. Record 157 exact-input re-links and the static size reduction alongside the 108 removed `raise` imports, version requirements and unmeasured PLT/runtime cost.
- ARM hardware divide: record D4's 409,816 B matched 32-bit helper-code ceiling, clearly excluding 64-bit division; retain ISA and ABI gate. The 735,400 B all-class number belongs to a broader helper-sharing hypothesis.
- Symbol visibility / DSO consolidation: record D7's direct-consumer and same-name-symbol screens as *opportunities*, not verified savings. Explicitly preserve `dlsym`/SDK and runtime-flavor caveats.
- Native libgcc priority prototype v2: mark NO-GO despite check-lld pass; ABI and size gates failed.

### DELIVERY_MATRIX.md

- EHABI correctness patch: static real-component input-description coverage is complete, but runtime exception behavior and product verification remain open. Do not equate pre-fix image savings with post-fix image savings.
- D6: no RPM Candidate was built; record only unstripped exact-link result and failed ABI gate.
- D4/D7: mark read-only Baseline rootfs census complete; do not list as delivered product optimization.

### HQ_SUMMARY_ZH_EN.md

- Chinese: “ARM EHABI 修复后的 2,555 个实际组件折叠均通过输入级展开描述一致性审计；原版链接器有 77 个不一致折叠。真机异常路径仍待验证。”
- English: “All 2,555 repaired folds in the sampled components have matching input EHABI descriptors; the original linker produced 77 descriptor-mismatched folds. Target runtime exception paths remain untested.”
- Chinese: “GStreamer 157 个精确复现重链接显示，共享 helper 可使未 strip ELF 静态体积减少 657,040 字节，但 108 个非 helper 导入发生变化，当前方案未通过 ABI 门槛，未构建 RPM。”
- English: “Exact replay of 157 GStreamer links showed a 657,040-byte static reduction in unstripped ELFs from shared helpers, but 108 non-helper imports changed. The current candidate failed its ABI gate; no RPM was built.”
- Mention D7 only as a quantified **research screen**: dynamic symbol metadata is 64.14 MB in the Baseline rootfs; overlapping exported names in TFLite, gRPC and OpenBLAS variants require source/ABI review. No TV product gain or RPi4 memory/performance gain was measured by this batch.

## Evidence index

- [D1 fix cost](../safe_icf_postfix_components_2026_12_10/FIX_COST_R3.md)
- [D2 EHABI input audit](EHABI_INPUT_AUDIT.md)
- [D3 v2 prototype](../lld_libcall_static_binding_prototype_2026_12_10/V2_REPORT.md)
- [D4 helper census](../hwdiv_helper_census_2026_12_10/REPORT.md)
- [D6 shared-helper re-links](../shared_runtime_helpers_2026_12_10/REPORT.md)
- [D7 size attribution](../image_size_attribution_2026_12_10/REPORT.md)
- [Task status](STATUS.json)
