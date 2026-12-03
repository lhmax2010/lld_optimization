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
| Phase 3.1 L3 · 试验准备 | A1/A2/E1 冻结，恢复 PMU 后重新预检与 pilot，正式实机 A/B HOLD | [执行与准入计划](research/phase3/PHASE3_L3_EXECUTION_PLAN.md) |
| Phase 3.1 L3.1 · 设备预检 | 硬件 PMU 门禁失败，0/6 对 pilot，正式 A/B HOLD | [报告与回执](research/phase3/PHASE3_L3_PREFLIGHT_REPORT.md) |
| Phase 3.1 L3.1 · PMU 根因 | 启动内核缺少 A72 PMUv3 驱动，正式 A/B HOLD | [根因证据](research/phase3/PMU_ROOT_CAUSE_ANALYSIS.md) · [恢复和独立准入](research/phase3/PMU_RECOVERY_PLAN.md) |
| Phase 3.2a · ARM32 Temporal Runtime | T0–T3 通过，ARMv7l QEMU 的真实 profraw、merge/show/order 可复现 | [功能验收](research/phase3/PHASE3_2A_TEMPORAL_RUNTIME_REPORT.md) · [试验回执](research/phase3/evidence/3.2a/run/results.json) |
| Phase 3.2b-1 · FFmpeg Temporal PoC | QEMU 真 profile 与解码验证通过，Release 身份门禁未达标，E0/E1/F0 HOLD | [阶段报告](research/phase3/PHASE3_2B1_REPORT.md) · [映射](research/phase3/FUNCTION_IDENTITY_MAPPING.md) |
| Phase 3.2b-1R · Function Identity Compatibility | 名称与已知字节门禁通过，E0 CONDITIONAL GO，E1 待 E0 实验通过，F0 HOLD | [验收报告](research/phase3/IDENTITY_COMPATIBILITY_REPORT.md) · [对照](research/phase3/IDENTITY_COMPATIBILITY_COMPARISON.tsv) |
| Phase 3.2b-2a · Real Temporal E0 | 明确节序与首帧页覆盖改善，原调用边距离增加，E1 CONDITIONAL GO，F0 HOLD | [E0 报告](research/phase3/PHASE3_2B2A_E0_REPORT.md) · [布局与体积](research/phase3/E0_LAYOUT_COMPARISON.tsv) |
| Phase 3.2b-2b · Temporal Orderfile + CDSort E1 | 保留 E0 启动页，静态调用距离低于 E0、高于 A2，四组逐像素通过。E1 保留为实机候选，独立评审 `PASS_WITH_OPEN_ISSUES`，A1/A2/E0/E1 已冻结 | [E1 报告](research/phase3/PHASE3_2B2B_E1_REPORT.md) · [四组对照](research/phase3/E1_LAYOUT_COMPARISON.tsv) |
| Phase 3.3a · 技术总结与产品指南 | 已独立评审，正式结项 `PASS_WITH_OPEN_ISSUES` | [总结](research/phase3/PHASE3_SUMMARY.md) · [应用指南](research/phase3/LLVM_ORDERFILE_APPLICATION_GUIDE.md) · [研究路线](research/phase3/LLVM_ENHANCEMENT_ROADMAP.md) |
| Phase 3.3b · Startup-constrained Layout | 独立评审 `PASS_WITH_OPEN_ISSUES`，H1 通过冻结的离线门禁 | [报告](research/phase3/STARTUP_CONSTRAINED_LAYOUT_REPORT.md) · [指标 TSV](research/phase3/HYBRID_LAYOUT_COMPARISON.tsv) · [模型](research/phase3/OFFLINE_LAYOUT_MODEL_VALIDATION.md) |
| Phase 3.3c · H1 Real Link Validation | 三次真实链接确定性一致，4,564 节命中模型，CRT、ABI、unwind 和 142 帧 QEMU oracle 通过 | [报告](research/phase3/H1_REAL_LINK_REPORT.md) · [对照](research/phase3/H1_REAL_LINK_COMPARISON.tsv) · [模型误差](research/phase3/MODEL_PREDICTION_ERROR.md) |
| 历史 Unified Orderfile Workflow v0.1 | 真实双采集路径的 2×2 生成器对照完成，八次 Release 链接及 568 帧 I420 通过，产品启用 HOLD | [PoC](UNIFIED_WORKFLOW_POC_REPORT.md) · [历史 CLI](workflow/workflow.py) · [指标](WORKFLOW_COMPARISON.tsv) |
| FFmpeg LLVM Orderfile Generation Workflow v0.1 | 已冻结，`PASS_WITH_OPEN_ISSUES`。P0/P1 已关闭。固定输入 ELF/Map 失配门禁已通过离线测试。保留 199 条名单、E0/E1 字节回归回执和 426 帧 QEMU Oracle | [复现](workflow/README.md) · [验收](workflow/REPORT.md) · [v0.2 TODO](workflow/V0.2_TODO.md) |
| FFmpeg LLVM Orderfile Workflow v0.2 · 策略对照 | 已正式冻结，`PASS_WITH_OPEN_ISSUES`，P1 闭环。E1（`ffmpeg.order` + CDSort）为实机综合候选。H1 仅静态，实机 UNKNOWN。G1 证据不足，S1 留出退化，稳态未分胜负，PMU 正式 A/B HOLD | [最终结项](workflow/strategy/FINAL_EXTENDED_POC_REPORT.md) · [实机结果](workflow/strategy/REAL_DEVICE_POC_REPORT.md) · [冻结问题](workflow/strategy/FREEZE_OPEN_ISSUES.md) |
| 后续阶段 | H2、F0、BP Replay、实机 A/B HOLD，后续实验独立授权 | [产品数据](research/phase1/WEBENGINE_DATA_REQUEST.md) · [恢复后实机计划](research/phase3/PHASE3_L3_EXECUTION_PLAN.md) |

FFmpeg 8.0.1 ARMv7l 的固定输入静态对照中，纯 Orderfile（E0 对 A1）使 4 KiB/64 KiB 启动页减少 53.57%/80%，87 条边的加权中点距离增加 41.93%。单独开启 CDSort（A2 对 A1）使距离减少 77.63%。E1 相对 A1 保持相同启动页降幅，距离减少 74.15%，相对 A2 距离增加 15.55%。四组 ABI、有效 unwind 和 QEMU 逐帧像素对照通过，实机性能为 `UNKNOWN`。 [四组 TSV](workflow/LLVM_ORDERFILE_COMPARISON.tsv)

匹配的 ARM32 Temporal Runtime 已通过 QEMU 功能及真实 FFmpeg profile 验证。实机 L3.1 完成 0/6 对 pilot，测量仍为 UNKNOWN。恢复 PMU 后主配对为 A2→E1，次配对为 A1→A2，各需独立预检、pilot 和授权。 [L3 计划](research/phase3/PHASE3_L3_EXECUTION_PLAN.md) · [开放问题](research/phase1/OPEN_ISSUES.md) · [公开证据边界](PUBLIC_ARCHIVE.md)
