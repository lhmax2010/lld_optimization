# Orderfile 与 LLVM 代码布局研究

从零运行 FFmpeg 8.0.1 x86_64 的 LLVM Orderfile 流程，可按阶段执行，支持 LLVM BP 与 Google Clustering。 [Standalone 中文指南](workflow/standalone/USER_GUIDE.md) · [实测结果](workflow/standalone/VALIDATION.md)

本目录归档 LLVM/LLD 22.1.8、ARMv7l Thumb-2 与 AArch64 的布局设计、Validator v0 和受控实验。公开证据覆盖 Phase 1–3.3c。当前状态和准入门禁见[项目状态](STATUS.md)。

FFmpeg LLVM Orderfile Generation Workflow v0.1 已冻结，验收为 `PASS_WITH_OPEN_ISSUES`。纯 Orderfile 缩小启动页覆盖，CDSort 降低加权调用距离。E1 保留启动页收益，调用距离低于 A1、高于只启用 CDSort 的 A2。以上为静态布局结果，实机性能为 `UNKNOWN`。 [复现入口](workflow/README.md) · [实际名单](workflow/ffmpeg.order) · [量化对照](workflow/LLVM_ORDERFILE_COMPARISON.tsv) · [v0.2 TODO](workflow/V0.2_TODO.md)

独立 v0.2 PoC 已冻结，`PASS_WITH_OPEN_ISSUES`。E1（`ffmpeg.order` + CDSort）保留为 RPi4 实机综合候选，H1 静态候选单列。 [扩展入口](workflow/strategy/README.md) · [最终结项](workflow/strategy/FINAL_EXTENDED_POC_REPORT.md) · [真实设备对照](workflow/strategy/REAL_DEVICE_POC_REPORT.md) · [证据组装与复算](workflow/strategy/EVIDENCE_PROVENANCE.md)

## 独立 Review 入口

| 目的 | 阅读入口 |
|---|---|
| 查阅 Phase 1–3 技术结论、应用与后续研究 | [阶段总结](research/phase3/PHASE3_SUMMARY.md) · [应用指南](research/phase3/LLVM_ORDERFILE_APPLICATION_GUIDE.md) · [研究路线](research/phase3/LLVM_ENHANCEMENT_ROADMAP.md) |
| 复验保持启动前缀的残余布局 | [H1 可行性](research/phase3/STARTUP_CONSTRAINED_LAYOUT_REPORT.md) · [模型校验](research/phase3/OFFLINE_LAYOUT_MODEL_VALIDATION.md) · [离线复现](research/phase3/evidence/3.3b/REPLAY.md) |
| 核查 H1 的真实节序、CRT 与功能 | [真实链接报告](research/phase3/H1_REAL_LINK_REPORT.md) · [模型误差](research/phase3/MODEL_PREDICTION_ERROR.md) · [复验](research/phase3/evidence/3.3c/REPLAY.md) |
| 设计、算法和验收门禁 | [v1.2 设计](Tizen_LLVM_Orderfile_Design_CN_v1.2.md) · [v1.1](Tizen_LLVM_Orderfile_Design_CN_v1.1.md) · [v1.0](Tizen_LLVM_Orderfile_Design_CN.md) |
| 核对源码身份、适用范围与假设 | [Phase 1 结项](research/phase1/PHASE1_FINAL_REPORT.md) · [源码证据矩阵](research/phase1/SOURCE_EVIDENCE_MATRIX.md) · [开放问题](research/phase1/OPEN_ISSUES.md) |
| 核对算法与工具能力 | [Phase 2 结项](research/phase2/PHASE2_FINAL_REPORT.md) · [Validator v0](research/phase2/validator/README.md) · [原生布局 TSV](research/phase2/NATIVE_LAYOUT_EVALUATION.tsv) |
| 核对真实组件的单变量归因 | [Phase 3.1 FFmpeg](research/phase3/PHASE3_1_REPORT.md) · [对照 TSV](research/phase3/FFMPEG_CDSORT_COMPARISON.tsv) · [CGProfile](research/phase3/CGPROFILE_EFFECTIVENESS.md) · [Thunk 与体积](research/phase3/THUNK_AND_SIZE_ANALYSIS.md) |
| 核对实机 A/B 准入、CABAC 诊断和回退门禁 | [Phase 3 L3 更新计划](research/phase3/PHASE3_L3_EXECUTION_PLAN.md) · [L3.1 预检](research/phase3/PHASE3_L3_PREFLIGHT_REPORT.md) |
| 复核 ARMv7l PMU 缺失及恢复准入 | [根因证据](research/phase3/PMU_ROOT_CAUSE_ANALYSIS.md) · [恢复计划](research/phase3/PMU_RECOVERY_PLAN.md) |
| 复验 ARM32 Temporal Runtime | [Phase 3.2a 报告](research/phase3/PHASE3_2A_TEMPORAL_RUNTIME_REPORT.md) · [夹具与复验命令](research/phase3/evidence/3.2a/REPLAY.md) |
| 复验 FFmpeg Temporal profile 和 Release 名字覆盖 | [Phase 3.2b-1 报告](research/phase3/PHASE3_2B1_REPORT.md) · [指标](research/phase3/TEMPORAL_PROFILE_METRICS.tsv) · [复验命令](research/phase3/evidence/3.2b1/REPLAY.md) |
| 复核 Temporal 与 AutoFDO 的内部函数身份 | [3.2b-1R 报告](research/phase3/IDENTITY_COMPATIBILITY_REPORT.md) · [对照 TSV](research/phase3/IDENTITY_COMPATIBILITY_COMPARISON.tsv) |
| 核对真实 Temporal Orderfile 的 E0 布局 | [E0 报告](research/phase3/PHASE3_2B2A_E0_REPORT.md) · [对照 TSV](research/phase3/E0_LAYOUT_COMPARISON.tsv) |
| 复核 Temporal Orderfile + CDSort 的 E1 布局与逐帧验证 | [E1 报告](research/phase3/PHASE3_2B2B_E1_REPORT.md) · [四组对照](research/phase3/E1_LAYOUT_COMPARISON.tsv) · [残余边分析](research/phase3/RESIDUAL_CDSORT_ANALYSIS.md) |
| 核对公开材料完整性 | [公开范围、目录与校验](PUBLIC_ARCHIVE.md) |

## 归档流程

本项目的永久公开归档位于 [GitHub main](https://github.com/lhmax2010/lld_optimization/tree/main/Orderfile)。每次归档先检查拟提交内容和 staged 路径，所有变更必须位于 `Orderfile/`，再直接提交并以 fast-forward push 到 `main`。直接 push 失败即停止并报告。禁止 PR、Draft PR、临时提交分支及 force push。

公开归档保留相对目录、可发布的分析与原始证据哈希。提交人需逐次排除保密资料、凭据、未经授权的源码、产品数据及大体积二进制。推送后核对远端 commit、文件列表和变更范围。
