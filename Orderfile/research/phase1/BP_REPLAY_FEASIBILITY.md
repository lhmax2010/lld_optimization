# WP1.3 BP 重放可行性

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

固定平台为 Tizen Base `de305f2c4de2721c7aeb5a677cd0ee32c3be505c` 对应 LLVM 22.1.8。使用设计 v1.2 的 E1/F0/J0/J1 命名，R 为同一源码、架构、编译输入、PGO/AutoFDO、LTO、GC/ICF 和链接配置。**[源码]** 是固定实现，**[产物]** 是已有文件，**[推导]** 是逻辑结论，**[方案]** 是下一轮候选，缺证据用 `UNKNOWN`。以下未编译或链接。[v1.2 实验矩阵](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L349) · [版本对照](LLD_VERSION_DIFF_MATRIX.md)

## E1、F0、J0、J1

| 组 | 组合与技术路径 | 现有目标证据及当前可行性 |
|---|---|---|
| E1 | **[源码]** 用 `llvm-profdata order` 从 Temporal profile 生成 E0 的原始精确名文件。实际链接使用该 `--symbol-ordering-file`，图模式为 CDSort、BP 关闭。先按完整对象图求 rank，名单覆盖匹配节，残余沿用图 rank。显式文本 `--call-graph-ordering-file` 与名单冲突。 | **原生可用，目标待证。** 必须有有效 Temporal trace、锚定的实际 linker argv 和有效对象图。没有有效 residual 调用边时，将图优化收益假设标 `NOT_APPLICABLE`，并保留 E0 可用性。自边过滤前可创建节点，若其 rank 仍改变实际布局，单独报告。 |
| 受控证据摘要 | — | — |
| J0 | **[方案]** 用可证明的 F0 成员及其 ISD 内顺序生成最小精确名名单，BP 关闭、图模式 none。 | **目标 BLOCKED。** 需先证明完整成员集合，加上每个目标节可用名字无外溢命中。真实 F0 未有该证据。 |
| J1 | **[方案]** 布局清单与 R 固定为通过验收的 J0，只把图模式切至 CDSort，BP 维持关闭。 | **依赖 J0，目标 BLOCKED。** 且需有效 residual ranks。该最小实验隔离图排序对残余的影响；原生算法先算全部图，残余只是未被名单覆盖的优先级。 |

源码见 `llvm/tools/llvm-profdata/llvm-profdata.cpp:3409–3471`、`lld/ELF/Driver.cpp:1188–1244,1922–1928,3510–3518`、`lld/ELF/Writer.cpp:1104–1168`。Target argv 必须确认显式 CDSort 是最后生效的设置。现有两版 Chromium GN 有条件发 `--no-call-graph-profile-sort`。E1 对 F0 同时包含身份、输入构图及 residual 差异，结果只能作端到端对比。先用 E0/E1 隔离 residual、E0/E2 隔离身份，E2/F0 记录交集及剩余差异。为保持训练输入相同，预先固定训练和留出 trace 集，E/F 读取同一份训练 profile。若 Offline 额外设置 num-test-traces，实际训练集合应重新对齐。[GN 事实](TIZEN_LAYOUT_CONFIG_MATRIX.md#逐项结论) · [v1.2 控制](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L375)

## 成员能否精确恢复

| 证据 | 可以得到 | 无法单独得到 |
|---|---|---|
| `--verbose-bp-section-orderer` | **[源码]** 计算前端 rank map 选中的 startup、function/data compression、相似组成员的数量和字节，加上可选 16 KiB 模型分数。 | 无成员名、input section index、ISD 或 rank。总数和总字节不足以归属单条记录。`lld/include/lld/Common/BPSectionOrdererBase.inc:295–365,367–419`。 |
| `--print-symbol-order` / time trace / debug text | **[源码]** symbol-order 文件写入在 HFSort/C³ 分支。BP scopes 记录 setup、build nodes 及 partitioning 等阶段。BPFunctionNode 有 dump 方法；该 ELF BP 入口无逐成员调用。 | 这些输出都未提供 BP section membership。BP core debug 的 bucket/node 数和运行状态不足以建立 ELF 映射。`lld/ELF/CallGraphSort.cpp:247–273,342–347`、`BPSectionOrdererBase.inc:84,158,286–293`、`llvm/lib/Support/BalancedPartitioning.cpp:24–27,79–110,129–132`。 |
| 现有 LLD link map | **[源码]** 可见最终 VMA/LMA、size/alignment、output section、对象与 input section 名、可打印符号。内部循环逐 ISD 输出，常规行没有 ISD ordinal；个别 script 字节/赋值行可辅助定位。 | 选中/未选中成员混合输出，缺 rank、origin、首代表符号选择和原始 input section index。需另收 script、对象清单和可确认的 ISD 边界。`lld/ELF/MapFile.cpp:55–75,150–213`、`Writer.cpp:341–352`。 |
| ELF + 配对 debuginfo | **[产物/源码]** 最终输出节、符号、地址、大小、segment、部分 Thumb/ICF alias 与 thunk 线索。 | 无通用输入节索引、GC 前历史、代表符号的遍历优先级、BP rank 或 provenance。仅同地址还不能判定 ICF。参见 `ICF.cpp:539–569` 和现有 paired ELF 证据。 |
| 原始 temporal profile、ICF/GC 诊断、脚本 | **[源码/推导]** 可收窄候选，绑定 trace 与 section，解释折叠/删除及投影限制。 | 对同名、根名碰撞、无代表名、不同 ISD 等情况，若缺实际 post-ICF 候选及枚举顺序，不能仅靠这些文本确认全部成员。 `BPSectionOrderer.cpp:74–96`、`BPSectionOrdererBase.inc:184–219`。 |

**[推导] 一般情形不可逆。** 例如同一 output 有两个 ISD，各自第一个 section 等长，且 ISD 均小于 thunk spacing。若 BP 只选择第一个 ISD 的首节，或只选择第二个的首节，两种结果都保持最终布局，verbose 同样显示一个等字节成员。用各自仅触及该首节的单条 trace，还会得到同样的模型页统计。此反例证明 map/ELF/汇总不能独立推出 membership。即使补充真实 trace，也须有实际代表符号与候选枚举才能做可证明的正向恢复。全 ELF 的 `nm -n` 还会把 residual 或后生成 thunk 等纳入列表，改变 J1 的处理范围。依据 `Writer.cpp:1173–1245,1247–1262,1518–1551`、`BPSectionOrdererBase.inc:346–419`。此反例为静态推导，未生成 ELF。

此项证据留在受控档案。

## 何种条件可交付 J0

1. **[方案] 首选既有证据或可证明的正向恢复。** 针对 startup-only F0，取得锁定 profile、完整 linker argv、已加载 native/LTO backend 对象、实际 post-GC/ICF canonical mapping、全局/local 符号的实际枚举及代表选取、section index、root→sections、ISD 和 map/ELF。由 `startupSectionIdxUNs` 的构图规则确定成员集合，以可核验的 F0 rank 或可信的每 ISD 最终投影恢复组内顺序。若后处理改变了成员顺序，需要 pre-placement rank 或可重建的后处理轨迹。锁定工具版本、输入顺序及哈希。若使用已有 `--reproduce` 包，单独校验是否含 temporal profile。BP 直走 InstrProfReader，响应文件和 version 收据本身不证明 profile 字节齐全。源码见 `Driver.cpp:687–694`、`BPSectionOrdererBase.inc:168–178,180–221`。
2. **[方案] 精确名可表示性。** 对每个 F0 成员选一个已证明命中该 canonical section 的精确名，可用唯一 alias。保留所有匹配候选和 rank/ISD 证据。LLD 的纯文本输入不带 TU 或 section index。若只可用的名字还命中 residual，或成员无可用名字，则该目标无法通过原生 Orderfile 完整重放，即使已知真实成员。跨 ISD 的全局 rank 不必相同，只要组内相对顺序、成员、后处理与无外溢命中都可核验。若 F0 确实选中非代码节，明确全局重放是否可表示，任何 code-only 子集必须单列。
3. **[方案] 固定检验。** 对比成员集合、同 ISD 相对顺序（忽略有证据的同 canonical aliases）、未选节集合、ranked block 区域、padding/thunk/页及 `.ARM.exidx`。比较 layout effect，不以绝对地址完全相同为验收项。若成员仅部分证实、存在不可解释的排序或已有证据无法区分，J0 保持 `BLOCKED`，J1 不进入。
4. **[方案] 若已有证据确实缺少 rank，再审阅最小观测需求。** 观测点为 `BPSectionOrdererBase.inc:295–344,415–419` 的 orderedSections 与 map；区分 startup/function/data 和 similarity 分组的 origin，并绑定 Writer 的 ISD 与最终地址。最少记录 build/link identity、input-file/member/section index、canonical key、代表符号、origin、rank、size/align、已知 ISD。先请构建方提供已有等效记录。v1.2 的 `--bp-dump-section-order` 仍是候选接口，当前 22.1.8 未见实现。任何新诊断或改变排序的补丁需单独批准；现阶段保留阻断和替代方案。[候选决策](LLVM_OPTIMIZATION_GAP_ANALYSIS.md)
