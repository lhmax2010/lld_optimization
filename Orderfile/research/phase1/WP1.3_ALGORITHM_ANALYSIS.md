# WP1.3 LLVM Native Algorithm Analysis

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**验收结论建议为 PASS_WITH_OPEN_ISSUES。** 已核对 CDSort、离线 `llvm-profdata order`、ELF 链接期 BP 与 Tizen Chromium Orderfile 的输入、目标函数和输出。E1、F0 有原生路径。现有诊断与产物不足以证明完整 F0 BP 成员，真实目标的 J0/J1 仍为 `BLOCKED`。本轮仅静态检查，沿用已验收的 WP1.1/WP1.2 证据。[比较矩阵](ALGORITHM_COMPARISON_MATRIX.md) · [BP Replay](BP_REPLAY_FEASIBILITY.md) · [技术缺口与优先级](LLVM_OPTIMIZATION_GAP_ANALYSIS.md)

## 证据等级与版本

此项证据留在受控档案。
- **[产物]** 已有日志、ELF、map 或 profile。FFmpeg 的 89 条原始输入边及此前 ARMv7l 排序夹具可复核。两份 WebEngine bundled LLD 的实际源码树、实际 BP/CDSort 采用及性能为 **[UNKNOWN]**。[WP1.2 数据流](CGPROFILE_DATA_FLOW.md) · [版本身份](LLD_VERSION_DIFF_MATRIX.md)
- **[推导]** 从静态数据结构或控制流推导的复杂度、可恢复性和反例。**[方案]** 表示待批准的建议、成本与验证设计。**[UNKNOWN]** 保留证据缺口。

## 1. CDSort

**[源码] 调用链与输入。** `lld/ELF/Driver.cpp:1097–1123,1188–1198,3503–3518` 在 LTO、GC、输出节分配和 ICF 后归并调用图的有向 input-section 对。若无 BP 分支且图非空，`Writer.cpp:1104–1117` 调 `CallGraphSort.cpp:279–347`。ELF adapter 过滤不同 output section 和零权重，创建节点后跳过自边。输入向量包括 section 字节数、按目标累计的入边权重、有向调用对及权重、源 section 内近似偏移 `(size+1)/2`。它不直接读取 temporal traces，也没有真实 callsite PC。数据进入 `llvm/lib/Transforms/Utils/CodeLayout.cpp:1457–1487` 的 `computeCacheDirectedLayout`。[上游 CDSort 源码](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Transforms/Utils/CodeLayout.cpp#L1035) · [ELF 数据流](CGPROFILE_DATA_FLOW.md)

**[源码] 节点、边与链。** `CodeLayout.cpp:1057–1125` 将节点 size 下限设为 1，先保存输入 counts 统计的 `TotalSamples` 与正计数节点 size 之和 `TotalSize`。建立带方向、count、offset 的 Jump 和入/出边，调整节点执行量为原计数、各入/出边计和的最大值。每个节点起始为单链；成对邻接用 `ChainEdge` 共持跳转列表。合并后更新链成员、ID、密度和邻接关系。 `TotalSamples/TotalSize` 在调整节点 count 之前计算。源码锚还有 `CodeLayout.cpp:233–256,266–279,281–362,473–489`。

**[源码] 目标函数。** 对要拼接的两条链 A/B，`CodeLayout.cpp:1250–1318` 计算以下增益。式中的 `size` 为节点 bytes 累加，不含对齐 padding。

| 项 | 22.1.8 实现 |
|---|---|
| Distance locality | 对两链之间的每条有向跳转，用 `count × d^(−p)`，其中 `d=|src_estimated_addr+offset−dst_estimated_addr|`，零距离以 0.1 代替；拼接时地址从 0 顺排。合并前基准统一用 `TotalSize` 当距离，合并后重算两链间跳转分数，差值为 `ΔD`。 |
| Frequency locality | 链密度 `ρ=执行量/bytes`，估计 `q=ρ×CacheSize/TotalSamples`。若 `ρ×CacheSize≥TotalSamples` 则 miss probability 为 0，否则为 `(1−q)^CacheEntries`。链的估计 miss cost 为执行量乘该概率。`ΔF=cost(A)+cost(B)−cost(A∪B)`。 |
| 合并评分 | `gain=ΔD+FrequencyScale×ΔF`。非负 gain 除以 `min(size(A),size(B))`，倾向先并短链。默认 `CacheEntries=16`、`CacheSize=2048 bytes`、`MaxChainSize=128 nodes`、`p=0.25`、`FrequencyScale=0.25`；这些是算法参数，未从目标 VM page 或硬件探测而来。 |

默认参数见 `llvm/include/llvm/Transforms/Utils/CodeLayout.h:60–73`；隐藏覆盖项见 `CodeLayout.cpp:118–135,1471–1487`。此为局部 gain 模型。最终 LLD 布局还受 ISD、显式名单、对齐、脚本及 thunk 影响。

**[源码] 聚类与结果。** 仅尝试 `A+B` 和 `B+A`，保留链内部顺序。按正收益（`EPS=1e-8`）和链 ID 管理 `std::set` 队列；取最大增益合并，重算受影响邻边，链节点上限约束后续合并候选。同增益时用 ID 偏向原索引次序。没有正收益时停止，剩余链按密度降序、链 ID 打破平局，展开为节点序列；LLD 赋负 rank，未入图的 section 留给 Writer 当前顺序。算法只以同 output section 过滤边，跨同一 output section 不同 ISD 的节点即使聚类，也不会被 Writer 调换 ISD。证据见 `CodeLayout.cpp:139–140,1129–1244,1323–1373`，`CallGraphSort.cpp:299–347`，`Writer.cpp:1173–1262`。

**[推导] 复杂度。** 设 `n` 个节点、`m` 条过滤后有向边，链和邻接的逻辑规模 `O(n+m)`。对一对链评估两个方向的评分开销与 `|A|+|B|+该链对的跳转数` 成正比。合并最多 `n−1` 次。若 `R` 为重评分在内的链对评估集合、`Q` 为队列更新次数，则评分、队列及最终排序的工作量可写成 `O(Σ_R(|A|+|B|+m_AB)+Q log(m+1)+n log n)`，另计链邻接线性查找、移动和删边。密集图或大度数节点会重复扫描，静态实现不能概括为单趟 `O(m log n)`。相关循环见 `CodeLayout.cpp:306–327,473–489,1108–1124,1130–1195,1302–1317`。没有做规模或 wall-time 基准。

## 2. 两种 BP 共用的分区内核

**[源码] 数据和目标。** `BPFunctionNode` 保存 64 位 node ID、去重的 32 位 utility IDs、Bucket 和输入序号。内核处理 function/section 与 utility 的二部关联，非有权调用图。每次二分中，utility 的签名 `(L,R)` 是两侧关联的节点数。源公式 `c(L,R)=−[L×log₂(L+1)+R×log₂(R+1)]`；移动增益为各受影响 utility 的 `oldCost−newCost` 之和，倾向将共享 utility 的节点放在一侧。平衡初始化按节点数分半，无 byte balance 约束。证据见 `llvm/include/llvm/Support/BalancedPartitioning.h:54–98,165–191`，`llvm/lib/Support/BalancedPartitioning.cpp:167–230,304–335`。[上游分区内核](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Support/BalancedPartitioning.cpp#L167)

**[源码] 策略。** 每个递归子问题先移除仅连一个节点或连所有节点的 utility，重编号并缓存左右移动的 gain。按 gain 分别排序左右候选并配对，两项估计 gain 之和转为非正时停止；每个单次移动以约 0.1 概率独立跳过。因此起始半分和按对尝试约束平衡，执行后两侧节点数可有偏差。以当前 RootBucket 初始化 PRNG。默认最大深度 18、每 split 最多 40 轮、task split depth 9。叶子按原输入序号赋连续 bucket，最后按 bucket stable sort。无全局最优保证。证据见 `BalancedPartitioning.cpp:79–165,167–208,211–301,304–316`，`BalancedPartitioning.h:86–98`。

**[推导] 复杂度。** 对含 `n_s` 个 node 和 `m_s` 条 utility incidence 的一个 split，预处理线性计数重编号，排序及每轮的常见开销为 `O(m_s+n_s log n_s)`（可用常规排序辅助空间）。左、右子问题互斥且只删 utility；以最大深度 `D`、每 split 迭代上限 `I` 估计分区 CPU 工作量为 `O(D×(I+1)×(m+n log n)+n log n)`，未包含 trace 建图、compression hashing 和线程开销。实际可提前停，稀疏存储规模随 `n+m`。依据 `BalancedPartitioning.cpp:106–164,167–269,304–326`。

## 3. Offline BP 和 ELF Link-time BP 的输入差异

| 环节 | Offline BP | ELF Link-time BP startup |
|---|---|---|
| 入口 | **[源码]** `llvm-profdata order` 的 `order_main` 读 InstrProfReader 全部记录，取 temporal traces，可留最后 N 条做粗略评估；默认留出 0。符号节点 ID 为 `FunctionNameRef`。 | **[源码]** `Driver.cpp:1200–1244` 解析 `--bp-startup-sort=function --irpgo-profile=<file>`，`Writer.cpp:1104–1117` 进入 BP。`runBalancedPartitioning` 从已完成 GC/ICF 的符号表收集 section。 |
| 身份与过滤 | **[源码]** 无目标 ELF/section。按 profile ID 聚合，同一 ID 在一条 trace 中记录首个 utility。输出解析后的 IRPGO 名称；文件名是注释，显式 ELF Orderfile 读取时忽略注释。 | **[源码]** 每个活、非空、非被折叠、有内容的 `InputSection` 选首个符合条件的 Defined，global 先于各对象 local。根名去 `.Tgm/.llvm./.__uniq.`；一个根名可扩展至多个候选，只取第一候选 section 的 size 作当前 trace 的增量。Startup 筛选本身不显式校验 `SHF_EXECINSTR`，应以最终成员类型核查。 |
| 时间窗口 | **[源码]** trace 位置从 0 开始，阈值起于 1，达到时将下一阈值设为当前序号的两倍。从 first utility 到该 trace 的最后 utility 全部连接，形成嵌套前缀。初始按所有 trace 中最早位置及 ID 排序；默认全局删除只连 1 个或覆盖超过半数函数的 utility。 | **[源码]** 按命中事件的原 trace 序号和累计 section bytes 构窗，每次命中均累计字节。达到 `timestamp≥cutoffTimestamp` 或 `currentSize≥cutoffSize` 即建 window，门槛分别更新为 `2×旧时间阈值` 和 `2×当前字节累积`。根名缺失先跳过，原 trace index 仍作为后续位置。按 first utility 到 trace 末尾建关联；初始按最早位置和 section index 排序。startup 建图无 Offline 全局 outlier 剔除，内核的 split 过滤仍生效。 |
| 多场景与权重 | **[源码]** 各条保留 trace 各自分配 utilities，`Trace.Weight` 未用于该算法；同场景更多 traces 可改变相对影响。 | **[源码]** 同样各 trace 分开、无 `Trace.Weight` 与业务 phase 参数。目标 section bytes 影响窗口而非内核平衡或分区成本。 |
| 结果 | **[源码]** 按 bucket 输出 symbol 行，不带目标 section 身份或最终布局。再经 ELF Orderfile 进行精确匹配。 | **[源码]** 依次拼接 startup、function compression（含邻置的近似重复）、data compression（及近似重复），为选中的 section 集赋负优先级。默认 F0 只走 startup。真正落位在 Writer 和后续 ARM 地址收敛之后。 |

证据为 `llvm/tools/llvm-profdata/llvm-profdata.cpp:488–494,3409–3471`、`llvm/include/llvm/ProfileData/InstrProf.h:427–442`、`llvm/lib/ProfileData/InstrProf.cpp:1071–1125`、`lld/ELF/BPSectionOrderer.cpp:28–100`、`lld/include/lld/Common/BPSectionOrdererBase.inc:159–293,295–344,415–419`。[上游链接期构图](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/include/lld/Common/BPSectionOrdererBase.inc#L152) · [输入与输出矩阵](ALGORITHM_COMPARISON_MATRIX.md)

**[源码] Compression 与 page 统计。** ELF compression 用 section 原字节的 4-byte sliding k-mers 及尾部字节作为相似性特征，排序去重，剔除很罕见或过普遍的 hash；可按聚合 hash 合并近似相似组用于优化邻接，并在输出时插回重复成员。它不做 ICF 折叠。可选 startup-compression 参数把哈希 utility 加入 startup nodes。Offline 留出统计假设每页 32 个函数并跳过未命中的函数；Link-time verbose 在已选节名下做顺接的 16 KiB 估算，循环为未命中步仍累计先前 touched 页数，末页用 `(start+size)/pageSize` 且包含端点。这两套统计分母和页模型不同，也没有进入分区 cost。证据见 `BPSectionOrderer.cpp:42–57`、`BPSectionOrdererBase.inc:77–149,239–263,309–344,346–412`、`llvm-profdata.cpp:3440–3458`。

**[推导] 建图和排序开销。** Offline 以总 trace event `T`、生成的 utility incidence `M` 和唯一节点 `N` 计，哈希表平均意义下，建图加初始排序 `O(T+M+N log N)`，再执行 BP。Link-time 另计符号枚举、根名到 section 的 set 插入、每个事件的一对多候选展开 `K`，以及后续 BP。Compression 可额外读取 section bytes，并对每节近似 `b` 个窗口哈希作排序去重，单节预处理最多 `O(b log b)`，全局相似分组及 BP 还需相应存储。没有实际资源数据。循环见 `InstrProf.cpp:1082–1125`、`BPSectionOrderer.cpp:42–56,74–96`、`BPSectionOrdererBase.inc:86–148,180–221`。

## WP1.4 准入建议

建议单独批准 WP1.4 的静态 AutoFDO 输入契约调查。先核对现有 FFmpeg 采样的事件、timestamp、MMAP/build ID、callchain/分支信息、丢样和时钟域，分别评估可生成加权调用图、稳定 phase-first-seen 序列和 Temporal IRPGO 等价输入的条件。现有 89 条派生边可用于核对端点格式，不能恢复完整启动轨迹。产品 BP/QB、Validator 实现及 LLVM 补丁继续依独立批准；WP1.4 未启动。[v1.2 §5](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L213) · [WP1.2 FFmpeg](CGPROFILE_DATA_FLOW.md) · [开放问题](OPEN_ISSUES.md)
