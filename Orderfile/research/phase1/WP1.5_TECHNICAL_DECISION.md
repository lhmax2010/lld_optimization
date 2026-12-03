# WP1.5 Technical Decision & PoC Planning

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**Phase 1 静态工作已完成，建议 `PASS_WITH_OPEN_ISSUES`。建议独立批准 Phase 2.1，范围为基于已有产物的 Validator v0 和 LLVM 原生行为验证准备。** 按 v1.2 保留 G0-design / G0 审核，产品输入及授权尚未齐备。下表是优先级与条件，代码、实验和产品采用均需对应阶段批准。[Phase 1 总报告](PHASE1_FINAL_REPORT.md) · [Phase 2 最小计划](PHASE2_EXECUTION_PLAN.md)

## 八项决策

| 方向 | 决策 | 证据与约束 | 允许继续的最小条件 |
|---|---|---|---|
| **Validator v0** | **GO · P0** | **[源码/产物]** LLD 精确匹配全局和本地符号，排序单位为活的 input section，受 ICF canonical section、ISD 与 Writer 后处理约束。已有 ARMv7l Native/ThinLTO argv、map、ELF 和缺名告警可作独立 oracle。 | 先复用已有证据实现离线 v0。按确切命中、唯一身份、存活、可排序与实放地址分别出证据。带偏差的历史名称覆盖仅用于回归参考。 [规格](ORDERFILE_VALIDATOR_SPEC.md) · [实物](WP1.2_CORRECTNESS.md#匹配与失效) |
| **E1 / F0** | **CONDITIONAL GO · P0** | **[源码]** E1 用 `llvm-profdata order` 产出名单，覆盖对象图 CDSort 的 rank；F0 以 Temporal IRPGO 直接做 post-ICF section BP，startup-only。两条路径原生可用。**[UNKNOWN]** 产品 Temporal、图、存活节及最终布局。 | 下一次执行门禁通过后，用小 ELF/真格式合成 trace 验证 E0/E1 和 A1/F0。产品对照要求 O1–O3/O11，先证明图有效和 trace 完整。E0/E2 比匹配；E2/F0 只能作固定输入的两条端到端路径对照。 [原生路径](BP_REPLAY_FEASIBILITY.md#e1f0j0j1) |
| **LTO Identity Mapping** | **CONDITIONAL GO · P1** | **[源码/产物]** ThinLTO promotion 实例的精确后缀可命中，裸名有缺失诊断。根名归一化可能命中多个 TU，ICF、inlining、冷片段与 Outliner 会改变符号/节身份。 | 2.1a 保留精确匹配和歧义，跨阶段来源留 2.1b。生产改写需 O2 的训练→消费 TU/模块、LTO backend 节及实际 argv。E0/E2 固定排序输入，检查新增唯一节、关键 phase 0 字节和零外溢。 [身份与布局限制](LLVM_OPTIMIZATION_GAP_ANALYSIS.md) |
| **Sampling** | **CONDITIONAL GO · P1** | IP 样本可估计代码覆盖，真实首序和调用边需要独立证据。 | 先验证同身份映射、相位和留出集。 |
| **Hybrid** | **HOLD** | **[源码]** B1/E1 可在显式固定名单后使用对象图 rank。F0 同开 BP/CDSort 时 Writer 选 BP；E1 的 CDSort 先算完整图再覆盖名单。**[UNKNOWN]** 产品上约束 residual 的互补收益，以及 Sampling + Temporal 的 phase 保真。 | 保留 B1/E1 原生对照。真正 native BP + residual 需 J0/J1 证据及 G5；Sampling + Temporal 需可配对的 raw、marker、entry/Temporal 参考和留出场景。 [Hybrid 技术缺口](LLVM_OPTIMIZATION_GAP_ANALYSIS.md) · [采样 Hybrid](SAMPLING_ORDERFILE_POC_SPEC.md#三种方案) |
| **BP Replay / J0、J1** | **NO-GO · 当前证据** | **[源码/推导]** BP verbose 为汇总，map/ELF 显示最终位置。一组相同位置可由不同 BP membership 和 rank 产生。一般无法准确逆推。对象 graph 的 `--print-symbol-order` 仅覆盖 HFSort。 | 只有可证明 F0 完整逐节 membership/rank 或可复核正向恢复、post-ICF canonical 节、ISD 和精确名可表示性确立，才重新评审 J0；J0 过关且残余图有效后才试 J1。 [可恢复性与反例](BP_REPLAY_FEASIBILITY.md#成员能否精确恢复) |
| **Page-aware** | **HOLD** | **[源码/推导]** CDSort 的距离/密度和 BP 的前缀 byte 窗口已有局部性模型。算法汇总使用估计页模型，最终对齐和映射另在 Writer/script 完成，实际 fault/PSS 仍 UNKNOWN。 | v0 记录真实 ELF file page/VA page 与热区密度，并注明 page size 与 PT_LOAD。只有可重复的实际布局差异、已绑定的 phase 参考及可验证的页代价，才评估外置 cost；产品收益按 G3。 [页模型及缺口](LLVM_OPTIMIZATION_GAP_ANALYSIS.md) |
| **Thunk-aware** | **HOLD** | **[源码/推导]** ARM32 原生处理 branch range、interworking、可执行 ISD 中插和 thunk 固定点。一般 layout cost 无逐重定位边界模型。目标没有可归因的 range thunk 回退证据。 | 先保留 ARM 小夹具 correctness 断言及 thunk/padding/unwind 统计。外置约束需真实 caller/target 重定位、范围或状态变化和显著回归；源码优化需 G5。 [ARM32 机制](WP1.2_CORRECTNESS.md#arm32-中插和-thunk) |

**决策口径。** GO 表示建议纳入下一阶段；CONDITIONAL GO 依赖表中条件；HOLD 保留方向、暂停新增投入；NO-GO 表示当前证据无法支持该候选的正确性。现阶段 LLVM patch 与诊断 patch 均不立项。没有因果证据时保留已批准的原生布局，或沿用产品既有显式配置。[v1.2 门禁](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L407) · [开放问题](OPEN_ISSUES.md)

## Phase 2.1 准入

此项证据留在受控档案。
