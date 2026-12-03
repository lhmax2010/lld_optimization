# WP1.3 LLVM 优化缺口和验证优先级

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

固定平台为 Tizen LLVM/LLD 22.1.8 `de305f2…`，上游锚 `llvmorg-22.1.8`。**[源码]** 为版本已绑定的实现，**[产物]** 为原有 ELF/日志，**[推导]** 为静态可行性推断，**[方案]** 及 **[假设]** 等待验证。价值是待验证的目标，成本是拿到输入后的相对工程工作量。未计构建队列、数据获得时间和设备验收。[原生算法分析](WP1.3_ALGORITHM_ANALYSIS.md) · [v1.2 §6](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L264)

## 已有能力与真实缺口

| 方向 | 已有能力 | 可以改善的技术缺口 | 仍待证的假设 |
|---|---|---|---|
| Hybrid | **[源码]** E1/B1 已能用显式名单覆盖目标节，保留其余 CDSort rank。F0 BP startup 使用实际 section 大小，另可添加 compression utilities。两个 native 选项同开时 Writer 只取 BP 作基础排版。 | **[推导]** 当前无“保留 link-time BP 成员，然后按有约束图专排 residual”的原生组合。E1/J1 的 CDSort 先算完整图再覆盖名单，覆盖节可能影响残余链的 rank，这与把 BP 成员从图中排除或设为锚有差异。J0 可在可证明成员和名字唯一时从外部表达 BP 排位。 | **[假设]** F0 对启动的作用和 E1 的残余稳态作用具有互补性。是否需要真正的 residual 图、是否有足够剩余活节/有效边、能否在 ISD 下获益均 UNKNOWN。 |
| Page-aware | **[源码]** BP 有 byte-aware 窗口和两种粗略页统计，CDSort 有距离、密度及 cache 模型。Writer 最后对齐并分配实际输出地址。 | **[推导]** 代价未显式考虑目标文件页、映射段、实际 section alignment、padding、进入顺序或跨页的 section。console 16 KiB/32 函数统计不能直接转成实际页曲线。可先从已有 map/ELF/trace 测量真正触及页下界和热代码密度。 | **[假设]** 将首阶段活跃代码集中到较少文件页能降低目标实际 I/O/fault/RSS。实际压缩块、预读、真实 phase、设备容量和访问缺失会改变方向，暂 UNKNOWN。 |
| Thunk-aware | **[源码]** ARM32 有 ISD 中插和地址固定点 thunk/reuse，PLT 和 interworking 已处理。CDSort 的距离为连续的模型，一般 layout cost 无 per-reloc 状态与阈值。 | **[推导]** 边约束应来自目标重定位、caller/target section、Thumb/ARM 状态、PLT 和可达范围。把 size proxy 当真实 branch relocation 的误差不可控。先从已有固定 ELF/map 做 thunk 归因，之后才评估外部生成器按风险调整 rank。 | **[假设]** 某目标 Orderfile 造成足够大的 range thunk 或 padding 开销值得加约束；interworking 本身可能独立于距离，有关实物和收益 UNKNOWN。 |
| 受控证据摘要 | — | — | — |

**源码锚。** Hybrid 看 `lld/ELF/Writer.cpp:1104–1168` 与 `CallGraphSort.cpp:299–333`。Page 看 `lld/include/lld/Common/BPSectionOrdererBase.inc:181–214,367–412`、`llvm/tools/llvm-profdata/llvm-profdata.cpp:3440–3458`、`llvm/lib/Transforms/Utils/CodeLayout.cpp:1271–1318`、`lld/ELF/LinkerScript.cpp:1203–1208,1264–1280`。Thunk 看 `lld/ELF/Writer.cpp:1222–1245,1518–1568`、`lld/ELF/Arch/ARM.cpp:386–491`、`lld/ELF/Relocations.cpp:1937–2016,2139–2202`。Identity 看 `lld/ELF/BPSectionOrderer.cpp:74–96`、`lld/Common/Utils.cpp:17–21`、`llvm/lib/Transforms/Utils/FunctionImportUtils.cpp:143–159,309–323`、Chromium `tizen_src/orderfile/tools/orderfile_tool.py:137–153,324–347`。[现有 promotion 与匹配证据](WP1.2_CORRECTNESS.md#匹配与失效) · [比较矩阵](ALGORITHM_COMPARISON_MATRIX.md)

## 候选优先级与最小验证

下表为 **[方案]**，本轮未执行。对每对比较分别冻结实际 R 和各自 link identity，保留 target、flags、相同的编译 profile、产物 hash、script、可用 edges 和 trace 分布。每个 ELF/map/argv 用各自的同一构建身份绑定。出现最终 band/段字节、fault 或性能的评价须另行授权进行。

| 优先级 | 候选及预期价值 | 实现成本和依赖 | 最小下一步与继续条件 |
|---|---|---|---|
| P0 | **证明基础有效性。** 核实现有平台 22.1.8 的真实目标 linker、有效图、profile 完整度与排序单位。收益是减少错误归因。 | 低至中。主要是收据、map/ELF 审计及 Validator 数据契约。WebEngine 权限和 archive 可用性另计。 | 用已有 ARMv7l Native/promotion map 验证匹配链。获取实际入口 argv/ISD 和产品图来源。之后若获批以 A1/A2 固定对象检验 CDSort 产生的 rank 和布局。无有效输入时标 NOT_APPLICABLE。 |
| P0 | **LTO-aware 唯一身份映射。** 可提高有效覆盖并区分 E/F 的算法差异与名字漂移。 | 中。现有生成器外置增强、少量 TU/section 证据和 Validator 支撑。先复用已有符号映射。 | 用已存在的 promotion 与别名产物核对，补同名不同 TU、GC/ICF 两个极小正反例的预期。对同一列表做 E0/E2，衡量每个 ISD 的有效唯一节和 phase 0 bytes，禁止从多个根名候选直接任选。 |
| P0 | **验证原生 E/F 路径。** 用既有接口比较匹配与启动局部性，确认原生路径能否满足目标。 | 中。需要带完整 trace 的 Temporal profile、固定 R、目标配套 link 产物和后续授权。 | 固定相同 trace 样本，做 E0/E1 与 E2/F0 的计划对照；隔离 CDSort、匹配和真实分区差异。只要已有方案有效，可以直接使用，LLVM 源码不需要变更。 |
| P1，有前提 | **Hybrid J0/J1。** 检查在保留 F0 startup 排位时，残余图是否能带来增量。 | 中；若没有成员来源或原生精确名不可表示则阻断。可能需要单独获批的最小证据导出。 | 先用本来就有成员清单的限域样本验证 J0；有真实 F0 的完整集合、可表示性、确定的 ISD 和 residual 才看 J1。先验收 membership/顺序一致，再检查有效残余图及启动/稳态权衡。 |
| P1，有前提 | **Page-aware 外置评估。** 量化当前 F/E 对真实页的差异，判断是否值得改变成本。 | 中到高。需要时间序列、节/文件 offset/align + 页大小口径。外部模型和自动化需批准后实现。 | 用冻结的短 trace 做按首触文件页前缀、unique pages 与热字节密度的静态比较。以 `PT_LOAD` 和目标页大小映射，页边界用半开范围，区分 VA 页、文件页和实际 page fault。若 F0/原生名单在独立留出场景已满足目标，停止增加算法。 |
| P2，有前提 | **ARM32 Thunk-aware 外置原型。** 约束已证实的敏感边，保留布局收益并控制代码体积、unwind 风险。 | 高。匹配 ARM/Thumb 重定位与 thunk provenance，处理收敛后的地址。 | 先读已有非空 relocation/map 和 thunk 元数据。获批后用一个低于和一个跨阈值的最小 ARM/Thumb 案例，对照短/长 thunk、`.ARM.exidx`、padding，再以一个有真实回归的目标为试点。若变化仅为既有 interworking 或无重复可见代价，保持原生行为。 |
| P2，G5 条件 | **真实 native BP + residual CDSort 或新 cost。** 仅在原生和外置方案证明失效后评估作为源码方案。 | 高。接口兼容、诊断、确定性、跨 target 和上游维护。 | 需要真实 E/F 和 J0/J1 的互补证据、对现有出入口局限的可复核证明，以及单独批准。可审阅 J2 的最小替代，范围限定确证的缺口。 |

**决策依据。** E1 和 F0 可用是源码事实。F0/J0/J1 是否适合目标取决于真实输入，当前未能证明实际收益。页和 thunk 的方向先需要来源可信的可观测差异，名称覆盖和模型分数只能作为辅助。 [BP 重放门禁](BP_REPLAY_FEASIBILITY.md) · [Validator 规格](ORDERFILE_VALIDATOR_SPEC.md) · [v1.2 G5](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L407)
