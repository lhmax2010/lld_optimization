# WP1.4 Sampling Orderfile 最小 PoC 规格

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

范围为规格审阅。当期已经做过有限的 raw/ELF 只读核查；下面的生成器、候选排序、留出评分和部署均待后续批准。PoC 的问题是「采样能给指定 DSO 的启动布局提供多少可复现信息」。v1.2 Phase 4 的完整替代插桩与否不作为本 PoC 的通过条件。[设计 v1.2 §5.2](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L229) · [现有核查](WP1.4_AUTOFDO_INTEGRATION.md#本轮有限的原始数据分析)

## 三种方案

| 方案 | 数据与输出 | 可行性、限制及优先级 |
|---|---|---|
| **L1 Sampling Only** | 单 run 同事件的时间戳、leaf PC、精确映射及权重。按已有 marker 分相，生成 `first-seen` 和 `frequency` 两种 shortlist。无 marker 时只可输出有明确 `run-wide` 标签的候选。 | FFmpeg 已有足够数据实现离线基线。Codec 单次覆盖 3.53%–3.84% 的符号范围。短函数、低耗时入口和未采样线程可能缺失；样本间的事件只能反映可观测热度。适合作为 L2/L3 的对照。 |
| **L2 Multi-run Sampling** | 同工作负载、事件和 ELF 的多 run。每 run 去重 first-seen，对有生产定义的 phase 先分层，报告出现比例、归一化首次 rank、独立热度，按场景权重合并。短窗同线程邻接只作为可关的聚类特征。 | 先做离线可行性验证。Codec 三次并集 247/5,578（4.43%），首 20 重叠 Jaccard 33.3%–42.9%，近邻 proxy 跨 run Jaccard 约 51%。并集扩大，first-seen rank 仍不能直接认作启动首调用顺序。 |
| **L3 Hybrid Sampling + Temporal Trace** | 同一场景的可验证入口 trace 或原生 Temporal trace 提供 phase/先后和关键入口，采样补充热度、覆盖或未跟踪模块。以独立身份映射关联两个通道；给两个来源各存置信标记。 | 优先评估产品启动顺序。Chromium 已有 phase 0/1 entry 工具，原生 IRPGO 可提供首次访问 trace。当前 WebEngine 配套 raw、阶段对齐、目标 release 符号映射及独立真值为 UNKNOWN，不能评价 L3 实际准确率。 |

已采的同线程 PC 邻接可能跨越未采到的帧或是正常同函数内调度，排位算法可以把它作为 locality proxy。只有具备明确栈展开或分支事件、符号身份和上下文时才评价真实 directed call edges。两种权重分别报告，现有 FFmpeg 89 条派生 CGProfile 仅用于检查编译/链接管线。[采样能力](PROFILE_CAPABILITY_MATRIX.md) · [重复性证据](../../PUBLIC_ARCHIVE.md) · [编译器派生图](CGPROFILE_DATA_FLOW.md) · [Chromium 入口及 Temporal 算法](ALGORITHM_COMPARISON_MATRIX.md)

## 最小数据与比较方式

| 阶段 | 最小样本及做法 | 交付判定 |
|---|---|---|
| A 身份与指标冒烟 | 用三份已存在 M1 Thumb FFmpeg 样本及 build-ID 匹配的两个目标。两份 AArch64 小程序样本只分别验证各自事件字段和映射，不视为 repeats。按真实字段启用能力。可用的负例包括：已留存 M1 的无 TIME 投影、prefreeze 缺 codec Build ID、无 callchain/branch 的 raw 和原生 profgen 拒接 IP 投影的回执。 | 确认字段归因、可重复映射和已知缺口。无 marker 不给出 startup score，无真值不报告具体 edge 或 startup recall 数值。输入、度量、规则版本和 SHA 可复查。 |
| B 近似排序的离线评估 | 事先冻结 L1 首次 rank 和 event 热度基线，再用 M1 三 run 做留一 run 的 3 折描述性对比。每个 L1 训练单 run 结果单报，L2 用另外两 run。记录两-run 并集增量，按同一 set 和阶段比较；聚类邻近阈值（诊断用 1 ms）只预登记，不能由留出集回调。 | 报告每折 top-K、共见顺序、覆盖与有效样本数。可度量采样自身重复性；业务阶段、真实首序和真实动态调用关系仍 UNKNOWN。 |
| C 产品和 Hybrid 入口 | 先请求既有同目标 WebEngine ARMv7l 的原始采样、入口或 Temporal trace、场景 marker、release 映射与最终对象证据。最少一项训练场景加一项从未用于调参的留出场景；有足够现成数据时目标为各至少三次独立 run。若缺输入，提交缺项和候选性，不新采。Chromium 插桩同样可能扰动顺序，IRPGO 首次访问轨迹也可能截断。参考 trace 质量及源到链接身份映射须先确认。 | 分别报告训练/留出、phase 0/1、每 DSO、可证实映射和歧义。只有 C 的身份/时钟/marker/参考完整性确证后才报告启动精确率和召回。AArch64 产品证据补齐后独立评估，不把小型 fixture 作为等价基线。 |

预先固定同一源码、目标/ABI、编译器/LLD、ThinLTO、ICF、GC、PGO、符号范围与相同 page 模型。若插桩参考与 release Build ID 必然不同，保留双向唯一映射、丢弃歧义并报告误差。对照的显式名单是唯一计划改变的链接输入。现有 CDSort/BP 的残余参与仅在确有实际开关、图或逐节 rank 时归因。A–C 规格本身无需 LLD patch。[Validator 规格](ORDERFILE_VALIDATOR_SPEC.md) · [BP 归因限制](BP_REPLAY_FEASIBILITY.md) · [开放问题](OPEN_ISSUES.md)

## 度量、验收和以后才执行的验证

- **采样覆盖。** 函数覆盖用可证明的唯一代码范围与范围并集作分母，字节覆盖用相同规则的并集。单次、训练合并和留出分开。线位置可用率独立于 ELF 符号范围覆盖。若存在有效参考，另外统计按 phase 的候选精确率和真值召回率及其范围字节版本；列未绑定/歧义的参考比例，不能从精确率分母中静默删除。
- **时序。** 逐 run 使用同域 phase marker；同时报告 top-K Jaccard、共同函数可比 pair 的 concordance/反序率及有效 pair 分母。近似序列的 ties、截断或没有观测到的函数单列。未证明同一时域时仅可比较每 run 的相对顺序。
- **边质量。** 报告候选唯一边、带权重复性、参与线程和窗口设置。在有独立真值的可比阶段与范围时报告 directed edge precision/recall 及未符号化比例，无真值输出 UNKNOWN。使用 CGProfile 前仍须单独核对编译器派生、最终 linker 和活节解析。
- **布局。** 有目标最终产物时区分 raw exact、唯一可排序节、ISD 内反序、实际最终页/padding/thunk。理论页模型同时记录 page size、PT_LOAD、跨页函数与排序残余，和真机 page fault 分开放。v1.2 的 95%/90%/80% 是 Validator 兼容性试行阈值，需要校准，不能套给采样覆盖。
- **通过口径。** A/B 的通过标准为已有数据可追溯、同输入可复现、每个结果带分母与未知项。是否建议进入产品候选取决于 C 的留出结果、关键 phase 0 的覆盖和可靠身份；当前这些条件尚未验证。优先推进 L2 的离线证据，收到参考后再比较 L3。任何实验链接或性能验证均保留给对应批准阶段。

[统计与门限设计](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L329) · [范围覆盖](../../PUBLIC_ARCHIVE.md) · [布局验证标准](ORDERFILE_VALIDATOR_SPEC.md#指标与门禁) · [WP1.4 验收建议](WP1.4_AUTOFDO_INTEGRATION.md#结论及-wp15-准入)
