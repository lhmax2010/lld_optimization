# Phase 3.3a 技术总结

2026-12-03 · **结项建议 `PASS_WITH_OPEN_ISSUES`。** Phase 1 / Phase 2 已验收，FFmpeg E1 已独立评审通过，A1/A2/E0/E1 四组产物已冻结。FFmpeg 8.0.1 ARMv7l 上，Temporal 显式名单与 AutoFDO CDSort 可在固定 Release 对象上组合使用。E1 保留 E0 的启动节序与页足迹，并将 87 条固定调用边的加权距离降低 81.78%。A2 仍拥有四组最低的全图加权距离。产品应用建议采用两条独立基线验证。正式实机 A/B、F0 和 BP Replay 均为 **HOLD**。 [应用指南](LLVM_ORDERFILE_APPLICATION_GUIDE.md) · [实机计划](PHASE3_L3_EXECUTION_PLAN.md) · [研究路线](LLVM_ENHANCEMENT_ROADMAP.md)

## 证据等级

| 等级 | 复核要求与适用范围 |
|---|---|
| 源码 | 固定版本、文件、行号，解释算法与条件。 |
| 配置 | 绑定可执行工具的版本、哈希、展开 argv 或实际日志。工具帮助只证明声明的选项，是否使用还需展开参数，是否生效还需匹配产物。 |
| 产物 | 用已有对象、profile、Map、ELF、日志及其哈希复核。L0 为受控夹具，L2 为真实组件同输入链接审计。QEMU 解码和 profile 输出为独立功能证据，设备 L3 仍待完成。 |
| 推导 | 可从上述证据重算，如输入节身份、ISD、固定范围页并集、加权距离。Validator 使用 `DERIVED`，可直接核对的配置和产物记 `DIRECT`。 |
| 方案 / UNKNOWN | 计划的门禁和假设为方案。缺输入、符号映射、真实配置或测量时为 UNKNOWN，覆盖率未知字节、缺页、代码 RSS、PSS、时延和 PMU 数据各自追踪。 |

[证据与源码索引](../phase1/SOURCE_EVIDENCE_MATRIX.md) · [Validator 报告契约](../phase2/validator/README.md)

## Phase 1 与 Phase 2 成果

| 里程碑 | 已验证和量化结果 |
|---|---|
| WP1.1 · 源码与配置 | LLVM 22.1.8 锁定为 `llvmorg-22.1.8` / `ca7933e47d3a3451d81e72ac174dcb5aa28b59d1`，归档官方 tarball 和 tag 文件 SHA256 核验回执。Tizen 开关、工具能力与最终启用状态按目标分列。实际发布 SRPM 和产品 bundled linker 的完整来源证据仍需补。**源码 / 配置。** [源码证据矩阵](../phase1/SOURCE_EVIDENCE_MATRIX.md) · [上游核验](../../evidence/source-provenance/upstream-verification.log) · [平台开关](../phase1/TIZEN_LAYOUT_CONFIG_MATRIX.md) |
| WP1.2 · 正确性 | `CGProfilePass` 产生调用估计，后端写 ELF 调用图和端点重定位，LLD 解析、汇总并筛选可用于排序的节对。显式名字按精确符号获节级优先级，优先级在输入节描述块（ISD）内落地。ThinLTO 重命名、GC、ICF、MachineOutliner 和函数拆分均要求匹配对象证据。原 8 个诊断对象的 89 条记录、178 个重定位、总权重 305 仅属于该子集。**源码 / 产物 / 推导。** [数据流](../phase1/CGPROFILE_DATA_FLOW.md) · [正确性](../phase1/WP1.2_CORRECTNESS.md) |
| WP1.3 · 原生算法 | CDSort 用节大小、边权和距离模型。Offline BP 从 Temporal 访问序列建立函数窗口。Native BP 用链接后代表节和自身的启动局部性代理。Native BP 的前缀字节预算及 verbose 的 16 KiB 顺接页估计均属内部模型。普通 Map、ELF、verbose 缺少一般可逆的 BP 成员与排序证据。**源码 / 推导。** [算法对照](../phase1/ALGORITHM_COMPARISON_MATRIX.md) · [重放可行性](../phase1/BP_REPLAY_FEASIBILITY.md) |
| WP1.4–1.5 · Profile 与项目门禁 | IP 采样的时间戳、映射和 Build ID 可用于已有数据范围内的核对。转换到 SampleProf 后无法恢复原事件时间线，缺采样频率、丢失信息或阶段 marker 时保留 UNKNOWN。采样首见与插桩首次访问应分别标注。优先 Validator、原生对照，Sampling 独立排期，Hybrid 待产品数据。**源码 / 产物 / 推导 / 方案。** [能力矩阵](../phase1/PROFILE_CAPABILITY_MATRIX.md) · [Phase 1 决策](../phase1/WP1.5_TECHNICAL_DECISION.md) |
| 2.1 · Validator v0 | v0a 六项，14 份 manifest 的 42 个文件逐字节一致，4 个预期拒绝保持。v0b 14 份 manifest 的 70 个输出重复一致。支持证据约束的 promotion/clone、GC/ICF 分类、字节区间去重及 CGProfile 统计。**产物。** [验收](../phase2/VALIDATOR_V0_REPORT.md) |
| 2.2a · ARMv7l LLD 原生机制 | 核心夹具 7 条图记录、总权重 1,304。节级显式顺序和残余 CDSort 均能生效。远跳夹具在同输入下 `.text` 减 12 B、ELF 减 80 B、padding 4→2 B。thunk 2→1、20→10 B，移除 range thunk 后保留 interworking thunk。关联节对 4/64 KiB 页为 2/2→1/1。**L0 产物 / 推导。** [夹具结果](../phase2/PHASE2_2A_REPORT.md) |
| 2.2b / 2.3 · Temporal 与 BP | 合成 profile 的 Offline 名单精确命中 3/5，3 对同 ISD 无反序。固定四名启动集合仍为 2/2 页，三名精确子集在 E0/E1 为 2/2→1/1 页。Native F0 的启动汇总为 3 节/12 B，逐节成员与内部 rank 仍 UNKNOWN。2.2a–2.2b 共 13 主组各三次，39 次的组内 ELF、Map 和诊断哈希一致。**L0 产物 / 推导。** [Temporal 敏感性](../phase2/TEMPORAL_PROFILE_VALIDATION.md) · [Phase 2 结项](../phase2/PHASE2_FINAL_REPORT.md) |

## Phase 3 真实组件证据

| 工作包 | 结论与证据级别 |
|---|---|
| 3.1 · FFmpeg ARMv7l AutoFDO | 纯 CDSort 对照完整扫描 379 个 ET_REL 实例，19 个带图，152 条原始记录/权重 1,554。87 条同域有效边权重 1,306，另外 65 条解析至共享库、不入本 DSO 内排。A1→A2 的加权距离 −77.63%，固定调用图热点页 31/6→26/3，最高权重 CABAC 边中点距离却由 20,516 B 增至 63,236 B。**L2 产物 / 推导。** [完整图](CGPROFILE_EFFECTIVENESS.md) · [A1/A2 报告](PHASE3_1_REPORT.md) |
| L3.1 · PMU | 原预检硬件门禁失败，完成 0/6 对 pilot。启动内核缺 A72 PMUv3 驱动，运行设备树已有 PMU/IRQ 描述。内核恢复单独跟踪。**设备配置 / 产物。性能 UNKNOWN。** [预检](PHASE3_L3_PREFLIGHT_REPORT.md) · [根因](PMU_ROOT_CAUSE_ANALYSIS.md) |
| 3.2a · ARM32 Temporal Runtime | 匹配 Tizen LLVM/Compiler-RT 22.1.8-1.6 在隔离 ARMv7l softfp sysroot 中通过 QEMU。最小程序的相反首次调用顺序、重复调用、未调用函数和负对照均通过。真实 profraw 及同序 merge、show、order 可复现。**QEMU 功能 / 产物。** [Runtime 报告](PHASE3_2A_TEMPORAL_RUNTIME_REPORT.md) |
| 3.2b-1 · 真实 FFmpeg Temporal | DSO 内 runtime、加载身份、阶段标记及真实 profraw 核对通过。单线程 100/17 帧场景 trace 分别为 200/185 项，重复 raw 一致。reservoir 1 只保留两条中的一条，长度 32 合计移除 321 项。双线程两次各有 222 项且集合相同，36 个位置不同。**QEMU 功能 / 产物。多线程先后为 UNKNOWN。** [真实 profile 报告](PHASE3_2B1_REPORT.md) |
| 3.2b-1R · 名字对齐 | 仅在训练侧对齐命名与 TU 路径。去掉 marker 后完整精确命中 123/203→199/203（98.03%），首帧前 110/162→158/162（97.53%）。已知训练字节覆盖从 79.14%→98.38%、79.74%→98.71%。完整/首帧前唯一同源 TU 为 155/135 项，大小 UNKNOWN 仍为 42/22 项。Root 任意命中为 199/158，其中唯一为 198/157。四个缺失身份有内联实例、无独立定义。一个 Root 跨 CABAC/CAVLC TU。**源码 / 产物 / 推导。** [命名对照](IDENTITY_COMPATIBILITY_REPORT.md) |
| 3.2b-2a / 2b · E0 / E1 | 199 个完整名来自冻结 trace。排除四个 marker 和四个无独立定义的身份。Map/ELF/输入节证据反查到连续 199 节前缀，同默认 ISD 19,701 对、零逆序。Validator 的直接 Map 关联为 123 项，完整证明另由精确 ET_REL 符号、节内偏移和最终地址补齐。E1 仅相对 E0 开 CDSort。残余 4,365 节的投影次序与 A2 相同。四组原件各三次链接重现 ELF、Map 和诊断。各 142 帧、合计 568 帧 I420 逐像素 oracle 通过。**L2 产物 / 推导 + QEMU 功能。** [E0](PHASE3_2B2A_E0_REPORT.md) · [E1](PHASE3_2B2B_E1_REPORT.md) · [重复性](evidence/3.2b2b/repeatability.json) · [逐帧证据](evidence/3.2b2b/oracle/oracle-results.json) |

## 冻结四组对照

A1 = AutoFDO，CDSort OFF。A2 = AutoFDO + CDSort。E0 = AutoFDO + Temporal 显式名单，CDSort OFF。E1 = AutoFDO + 同一名单 + CDSort。四组的 BP、ICF、GC、RELR 均关闭。产品应基于其自身固定配置作对照。A1→A2、A1→E0、E0→E1、A2→E1 可分别隔离一个布局开关或名单。

| 指标 | A1 | A2 | E0 | E1 |
|---|---:|---:|---:|---:|
| 固定 158 启动函数 4 KiB 页，VA/文件 | 84/84 | 90/90 | 39/39 | 39/39 |
| 固定 158 启动函数 64 KiB 页，VA/文件 | 20/20 | 20/21 | 4/4 | 4/4 |
| 调用图热点文件页 4/64 KiB | 31/6 | 26/3 | 35/6 | 28/3 |
| 87 边加权距离（B，caller 中心→callee 起点） | 150,991.75 | 33,781.35 | 214,301.98 | 39,035.61 |
| CABAC 最高权边双中心距离 / 节间距（B） | 20,612 / 0 | 63,140 / 42,528 | 20,612 / 0 | 31,948 / 11,336 |
| `.text` / 其中 padding（B） | 3,372,792 / 1,098 | 3,372,792 / 1,098 | 3,372,744 / 1,050 | 3,372,728 / 1,034 |
| Thunk 条数 / 字节 | 22 / 264 | 22 / 264 | 22 / 264 | 22 / 264 |
| `.ARM.exidx` / ELF（B） | 10,872 / 23,422,660 | 10,968 / 23,422,724 | 10,880 / 23,422,612 | 10,944 / 23,422,660 |
| 链接耗时中位数 / 峰值 RSS 上限（ms / KiB） | 70.96 / 141,332 | 72.97 / 141,640 | 97.71 / 133,788 | 74.44 / 135,076 |

固定启动集合的代码并集 156,428 B，E1 较 A2 的 4 KiB VA/文件页均少 51 页。整个执行 PT_LOAD 的 4/64 KiB 文件页始终为 826/53。22 个 thunk 均为 interworking，已验证范围内无 range-only thunk。四组 ABI 一致，4,564 个输入节的有效 unwind 等价。资源观察来自不同会话，保留原始值和测量口径。E0/E1 使用同一名单和启动集合。 [四组 TSV](E1_LAYOUT_COMPARISON.tsv) · [冻结名单](evidence/3.2b2a/E0.order) · [启动集合](evidence/3.2b2a/startup-symbols.txt) · [体积和 unwind](evidence/3.2b2b/size-unwind.json)

E0 较 A1 加权距离增加 41.93%。E1 较 E0 降低 81.78%，相对 A2 仍高 15.55%。E1 的改善中，固定与残余之间的 28 条边贡献 74.09%，残余之间的 11 条边贡献 25.91%。固定前缀内 48 条边距离保持不变，占有效权重 37.21%。布局、页足迹、运行正确性与物理设备的启动、稳态、内存和缓存效率分别验收。 [边类分解](RESIDUAL_CDSORT_ANALYSIS.md)

## 开放问题与决策

| 状态 | 关闭条件 |
|---|---|
| FFmpeg 产品级 L3 · HOLD | 恢复 PMU，在同一设备镜像通过普通用户计数、加载、oracle、缓存与回退预检，完成并验收新的 pilot。真实首帧、cycles/frame、PSS、code RSS、faults 均 UNKNOWN。 |
| WebEngine 应用 · CONDITIONAL GO，仅准备输入 | 取得目标 bundle 身份与展开 argv、配套对象和 ELF、训练/留出清单、同域业务 marker、CGProfile/Temporal receipts。取得同源证据后再申请受控布局及镜像实验。 |
| Validator v0 · 已冻结 | 真实 COMDAT/归档提取、Outliner/MFS 事件及目标 ThinLTO graph/重定位变体仍按既有缺口跟踪。 |
| Native BP/F0、BP Replay · HOLD | 先消除跨 TU Root 扩展的不确定性。需要真实逐节成员/rank、ISD 及可表达同一精确名单的证据，才可评估重放。 |
| 多线程 Temporal / Sampling / Hybrid · 独立研究 | 单线程证据支撑当前结论。跨线程时间语义尚未验证。采样路径需独立的事件时间、阶段、丢失分母和真实 ground truth。 |

[开放问题索引](../phase1/OPEN_ISSUES.md) · [产品数据清单](../phase1/WEBENGINE_DATA_REQUEST.md) · [恢复和回退](PHASE3_L3_EXECUTION_PLAN.md)
