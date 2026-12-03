# Orderfile 项目状态

归档日期 2026-12-03。阶段报告保留当时的决策和证据口径。本表记录当前边界。

| 工作包 | 状态 | 可独立复核的证据 |
|---|---|---|
| Phase 1 · WP1.1–1.5 | 静态调研结项，`PASS_WITH_OPEN_ISSUES` | [报告](research/phase1/PHASE1_FINAL_REPORT.md) · [技术决策](research/phase1/WP1.5_TECHNICAL_DECISION.md) · [证据矩阵](research/phase1/SOURCE_EVIDENCE_MATRIX.md) |
| Phase 2.1 · Validator v0 | 已验收并冻结 | [结果](research/phase2/VALIDATOR_V0_REPORT.md) · [接口和源码](research/phase2/validator/README.md) |
| Phase 2.2a · Native | ARMv7l 固定夹具验证显式优先、残余 CDSort、ISD 和 thunk；`PASS_WITH_OPEN_ISSUES` | [报告](research/phase2/PHASE2_2A_REPORT.md) · [测试](research/phase2/evidence/2.2a/audit/TEST_RESULTS.tsv) |
| Phase 2.2b · Temporal/BP | 合成 trace 已验证 Offline/Native BP；`PASS_WITH_OPEN_ISSUES` | [报告](research/phase2/PHASE2_2B_REPORT.md) · [对照](research/phase2/evidence/2.2b/audit/BP_COMPARISON.tsv) |
| Phase 2.3 · 结项 | Phase 2 正式验收 `PASS_WITH_OPEN_ISSUES` | [报告](research/phase2/PHASE2_FINAL_REPORT.md) · [ARM32 Runtime 缺口](research/phase2/ARM32_TEMPORAL_RUNTIME_GAP.md) |
| Phase 3.1 · FFmpeg | 主机链接和离线审计完成，独立评审验收 `PASS_WITH_OPEN_ISSUES` | [报告](research/phase3/PHASE3_1_REPORT.md) · [完整对照口径](research/phase3/FFMPEG_CDSORT_COMPARISON.tsv) |
| Phase 3.1 L3 · 试验准备 | 已冻结 ELF，核验公开 CABAC oracle，实机另行批准与预检 | [执行与准入计划](research/phase3/PHASE3_L3_EXECUTION_PLAN.md) |
| Phase 3.1 L3.1 · 设备预检 | 硬件 PMU 门禁失败，0/6 对 pilot，正式 A/B HOLD | [报告与回执](research/phase3/PHASE3_L3_PREFLIGHT_REPORT.md) |
| Phase 3.1 L3.1 · PMU 根因 | 启动内核缺少 A72 PMUv3 驱动，正式 A/B HOLD | [根因证据](research/phase3/PMU_ROOT_CAUSE_ANALYSIS.md) · [恢复和独立准入](research/phase3/PMU_RECOVERY_PLAN.md) |
| Phase 3.2a · ARM32 Temporal Runtime | T0–T3 通过，ARMv7l QEMU 的真实 profraw、merge/show/order 可复现 | [功能验收](research/phase3/PHASE3_2A_TEMPORAL_RUNTIME_REPORT.md) · [试验回执](research/phase3/evidence/3.2a/run/results.json) |
| Phase 3.2b-1 · FFmpeg Temporal PoC | QEMU 真 profile 与解码验证通过，Release 身份门禁未达标，E0/E1/F0 HOLD | [阶段报告](research/phase3/PHASE3_2B1_REPORT.md) · [映射](research/phase3/FUNCTION_IDENTITY_MAPPING.md) |
| Phase 3.2b-1R · Function Identity Compatibility | 名称与已知字节门禁通过，E0 CONDITIONAL GO，E1 待 E0 实验通过，F0 HOLD | [验收报告](research/phase3/IDENTITY_COMPATIBILITY_REPORT.md) · [对照](research/phase3/IDENTITY_COMPATIBILITY_COMPARISON.tsv) |
| Phase 3.2b-2a · Real Temporal E0 | 明确节序与首帧页覆盖改善，原调用边距离增加，E1 CONDITIONAL GO，F0 HOLD | [E0 报告](research/phase3/PHASE3_2B2A_E0_REPORT.md) · [布局与体积](research/phase3/E0_LAYOUT_COMPARISON.tsv) |
| Phase 3.2b-2b · Temporal Orderfile + CDSort E1 | 保留 E0 启动页，调用距离下降，四组逐像素通过；E1 保留为实机候选，F0 和实机 A/B HOLD | [E1 报告](research/phase3/PHASE3_2B2B_E1_REPORT.md) · [四组对照](research/phase3/E1_LAYOUT_COMPARISON.tsv) |
| 后续阶段 | 待单独授权 | [计划](research/phase2/PHASE3_EXECUTION_PLAN.md) |

Phase 3.1 固定 FFmpeg 8.0.1 ARMv7l AutoFDO 对象，仅切换 CDSort。87 条同域节对的加权中点距离下降 77.63%，固定热点页覆盖由 31/6 变为 26/3（4 KiB/64 KiB）。.text、thunk 数量和体积不变。运行期收益为 UNKNOWN。

ARM32 Temporal Runtime 已通过固定工具链与 ARM 用户态的最小功能门禁，真实组件和物理设备覆盖待验证。执行 L3.1 的设备提供软件计数器，普通会话的硬件 cycles/instructions 探测失败。正式 A/B 等待合格设备完成预检及 pilot。 [开放问题](research/phase1/OPEN_ISSUES.md) · [公开证据边界](PUBLIC_ARCHIVE.md)
