# Phase 1 静态调研结项报告

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**结项建议 `PASS_WITH_OPEN_ISSUES`（2026-12-02）。** WP1.1–WP1.4 已由用户按该状态验收，WP1.5 完成决策和 PoC 规划。固定源码的原生语义与保留小夹具的结果均已归档，WebEngine 的有效布局与产品收益仍待验证。Claude Code Review 为 `ACCEPT_WITH_CHANGES`，无 P0。获批的 Phase 2.1a 另有离线验收报告，实验 G0 仍待审。[技术决策](WP1.5_TECHNICAL_DECISION.md) · [最小实验计划](PHASE2_EXECUTION_PLAN.md) · [评审整改](../phase2/REVIEW_CLOSURE_MATRIX.md)

**证据等级。** **[源码]** 绑定固定版本和文件。**[配置]** 标明所在 scope 的真实命令、配置或日志。**[产物]** 为可核对身份的现存文件。**[推导]** 为可由前述证据复核的计算或限制。**[方案]** 为后续决策或估算。缺口写为 **[UNKNOWN]**。同一条可同时有源码与配置证据，实际采用和性能仍需目标产物独立证实。[证据与文件哈希](SOURCE_EVIDENCE_MATRIX.md)

## WP1.1–WP1.4 已验证结论

| 工作包 | 已验证结论及证据等级 | 范围及结项缺口 |
|---|---|---|
| 受控证据摘要 | — | — |
| **WP1.3 原生算法** | **[源码]** CDSort 用输入节大小、调用边权和距离/密度模型。Offline BP 对 Temporal trace 做函数分区。Link-time BP 使用 post-ICF 节及按字节翻倍的前缀窗口构造启动页代理，独立 verbose 以 16 KiB 顺接布局估算曲线面积。E1 与 F0 的原生接口均在平台源码。**[推导]** 现有 BP verbose、map/ELF 无法一般性恢复全部 BP membership/rank。 | **[UNKNOWN]** 平台 WebEngine 的 E1/F0 实物、ARMv7l Temporal runtime、有效路径及 residual 归因。页代理不涵盖真实文件偏移、alignment/padding、页大小及 I/O 粒度。E2/F0 只能比较端到端路径。J0/J1 目前阻断。 [原生分析](WP1.3_ALGORITHM_ANALYSIS.md) · [重放限制](BP_REPLAY_FEASIBILITY.md) |
| 受控证据摘要 | — | — |

此项证据留在受控档案。

## 技术缺口与优先处理

| 缺口 | 技术决策和剩余问题 |
|---|---|
| 可解释匹配和产品证据 | 先做 Validator v0。已知精确名、已存活和已排版分别度量，补训练到消费 TU 证据后才启用唯一 remap。O1/O2/O4/O8 分别追踪目标、输入节、SRPM 和实际 bundle。O6 跟踪 Next Browser 的实际名单消费。 |
| 原生 profile 路径选择 | 先在小夹具中隔离 A1/A2、B0/B1、E0/E1、A1/F0。产品 E/F 需要原生 Temporal、完整 trace、匹配 R 和有效图。O3/O5/O11 跟踪派生 CG、已有布局及 Temporal。 |
| 自动重放和组合 | BP rank 缺失不可从 map/ELF 一般恢复，J0/J1 暂停。保留原生 E1 明确名单覆盖，并记录 residual 原因。O9/O10 跟踪逐节证据。 |
| 采样和产品量化 | Multi-run Sampling 可作离线探索，Hybrid 等候产品 trace/phase；页、thunk 先记录真实静态计数。O12–O16 跟踪物理页、phase、AArch64、动态边与丢样/时钟，O7 独立签名仍可按需补。 |

O1–O16 保持开放。产品阻塞项和可晚补证据按具体比较划分。没有把历史 HQ 试验值替代当前组合的结果，也没有将静态页数解释为 fault 或 RSS。[开放问题](OPEN_ISSUES.md) · [HQ 数据请求](WEBENGINE_DATA_REQUEST.md)

## 结项与后续门禁

此项证据留在受控档案。

2.1a 为精确匹配、ISD 和静态页、身份及能力报告，2.1b 为跨阶段 provenance、加权覆盖和图统计。整改后 Validator 共 **3–5 人日**，Phase 2 共 **7–12 人日**，Sampling 独立排期。ARM32 的 A1/A2、B0/B1、E0/E1 将 `.text` 增量与 range/interworking thunk 指标列作放行门禁。新链接仍须独立批准并通过 G0-design/G0。L0 correctness 归 G1，产品输入绑定和布局归因归 G2，其余原生扩展、运行时与工程放行按 G3–G5。[设计 §8.4](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L400) · [执行计划](PHASE2_EXECUTION_PLAN.md)
