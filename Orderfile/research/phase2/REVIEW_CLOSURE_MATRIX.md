# Phase 1 Claude Review Closure Matrix

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**原评审 `ACCEPT_WITH_CHANGES`，无 P0。** 下表区分本轮已整改、后续计划已更新以及仍需源产物的证据。后续实验门禁仍独立审核。[Claude Review 原文](../../PUBLIC_ARCHIVE.md)

| Review ID | 整改与证据 | 处理结果 |
|---|---|---|
| P1-1 · 范围/预算 | 2.1a Core 1–2、2.1b 扩展 2–3 人日。Validator 总 3–5、Phase 2 总 7–12。Sampling 独立。 | 已整改。[Phase 2 计划](../phase1/PHASE2_EXECUTION_PLAN.md#顺序工量与退出物) |
| 受控证据摘要 | — | — |
| P1-3 · ARM32 thunk 门禁 | A1/A2、B0/B1、E0/E1 把 `.text`、range/interworking thunk 数/字节及归因列为主要门禁，比较前冻结限值；报告 A1 共同参考和各自成对增量。 | 计划已整改。实测待 2.2 / 产品权限。[门禁](../phase1/PHASE2_EXECUTION_PLAN.md#控制变量验收门禁与退出策略) |
| P1-4 · 证据等级 | E1/F0 原生为源码语义，ARMv7l Temporal runtime 为 UNKNOWN，89 条/权重 305 归类为 FFmpeg 小样的格式及生产证据。 | 已整改。[Phase 1 总报告](../phase1/PHASE1_FINAL_REPORT.md) |
| P1-5 · BP 页代理 | 记录 byte-wise prefixes 构造的启动页代理和 16 KiB verbose 曲线，后者独立于分区 cost。真实 page/alignment、file offset 和 I/O 粒度是增量研究。 | 已整改。[Phase 1 总报告](../phase1/PHASE1_FINAL_REPORT.md) · [算法证据](../phase1/WP1.3_ALGORITHM_ANALYSIS.md) |
| P2-1 · ISD 推导 | 在固定 LLD、完整 argv、经核对无 SECTIONS 和 positional ELF/bitcode 输入时，按可执行 output section 推导默认 ISD。仅无 `-T` 不足，LLD 还接受隐式 script。真实现存 map 与派生分组回归通过。 | 已整改。[v0a 说明](validator/README.md) · [测试](evidence/v0a/TEST_RESULTS.md) |
| P2-2 · ICF/GC 诊断 | 2.2 计划要求两边均保留 `-Map`、`--print-icf-sections`、`--print-gc-sections`、stderr，确认实际折叠/删除。 | 计划已整改，执行待独立授权。[Phase 2 计划](../phase1/PHASE2_EXECUTION_PLAN.md#控制变量验收门禁与退出策略) |
| P2-3 · O3 缩小范围 | 逐条比对现存 AFDO DSO .dynsym。28 条 peer-only callee 均是最终 import，另外无候选的 3 条亦为 UND。46 条同 DSO 候选中 32 条 DEF、14 条 ABSENT。按固定 reader，真实解析成 SharedSymbol 时拒绝；原链接器选择、入图权重和最终效果仍 UNKNOWN。 | 最终产物端点状态已闭合，O3 部分关闭。[逐条 TSV](../../PUBLIC_ARCHIVE.md) · [来源](../../PUBLIC_ARCHIVE.md) · [数据流](../phase1/CGPROFILE_DATA_FLOW.md) |
| P2-4 · CDSort 正例 | A1/A2 用 `.cg_profile` 汇编源写确定性有向边，复用 `cgprofile-obj.s`。FFmpeg 仅作格式审计。 | 计划已整改，执行待 2.2 授权。[实验矩阵](../phase1/PHASE2_EXECUTION_PLAN.md#授权后-l0-最小实验矩阵) |
| P2-5 · LTO 映射优先级 | LTO Identity Mapping 降为 P1。Phase 2.1a 做现存夹具精确命中/歧义，2.1b 才深入来源；产品映射受 O2 阻塞。 | 已整改。[技术决策](../phase1/WP1.5_TECHNICAL_DECISION.md#八项决策) |
