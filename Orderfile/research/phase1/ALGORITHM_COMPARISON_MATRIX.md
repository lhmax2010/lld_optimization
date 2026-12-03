# WP1.3 布局算法比较矩阵

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

此项证据留在受控档案。

## Tizen Chromium Orderfile 的打分

**[源码]** Recorder 按模块记录函数入口返回地址相对 ELF header 的偏移，去 ARM Thumb 位，使用 bitset 去重，单次采集分两阶段。记录无绝对时间戳或调用边频率。脚本对符号地址建立区间，通过二分定位偏移，符号 size 用于边界检查，一地址多别名时归一化首名。源码见 `tizen_src/orderfile/orderfile_instrumentation.cc:5–24,75–105,158–180`、`tizen_src/orderfile/tools/orderfile_tool.py:76–111,131–153,212–234`。[Recorder](../../PUBLIC_ARCHIVE.md) · [Symbolizer](../../PUBLIC_ARCHIVE.md)

**[源码]** 对有有效记录的 `--runs-dir` 输入，每个 phase 的第 `i` 个函数记录 `0.5×phase+0.5×i/phaseLength`，该 run 未触及的函数取 1。先求场景内 run 的均值，再求场景等权均值。`first_phase` 用于统计。最终按 `(score,name)` 排序，低覆盖的 phase 0 函数可能排在常见 phase 1 函数之后。多模块共享根名时取最低 score，再向目标模块的全部精确 variants 展开。单模块 `--dumps` 路径按 run 等权。源码见 `orderfile_tool.py:156–181,237–270,309–347,397–416`。[打分实现](../../PUBLIC_ARCHIVE.md)

**[推导]** 有 `T` 个事件及 `S` 个符号区间时，逐偏移定位为 `O(T log S)`。多场景打分对每个唯一根名扫描全部相关 run，为 `O(N×R)`，之后排序 `O(N log N)`，另加符号读取、variants 排序及输出。单模块 dumps 按已有记录求和并补计缺席次数。依据 `orderfile_tool.py:80–111,133–153,237–269,344–347,355–416`。

## 对照

| 维度 | Offline BP | Link-time BP startup | CDSort | Tizen Chromium Orderfile |
|---|---|---|---|---|
| 输入与排序单位 | [源码] Temporal IRPGO trace 的 FunctionNameRef。输出解析名列表。`InstrProf.cpp:1071–1099`、`llvm-profdata.cpp:3464–3469`。 | [源码] Temporal trace 加 post-GC/ICF input section、首个合格 Defined。输出 section rank。`BPSectionOrderer.cpp:65–100`、`BPSectionOrdererBase.inc:178–219,415–419`。 | [源码] post-GC/ICF 图、section size、调用权重和估算 offset。输出图节点 rank。`CallGraphSort.cpp:279–347`。 | [源码] 模块及 phase 的 entry offset、训练和目标符号表。输出精确符号列表。`orderfile_tool.py:131–153,212–234,309–347`。 |
| Function size | [源码] 无 size，分区按 node count，离线评估 32 functions/page。`llvm-profdata.cpp:3440–3458`。 | [源码] section bytes 构造阈值，候选碰撞时取首节 size。分区 cost 与平衡仍按节点。`BPSectionOrdererBase.inc:181–214`、`BalancedPartitioning.cpp:304–335`。 | [源码] section bytes 决定密度、近似地址和短链 gain 修正，零 size 按 1。`CodeLayout.cpp:1057–1070,1250–1318`。 | [源码] 符号 size 辅助 offset 查找，排序分数不含 size。`orderfile_tool.py:137–153,248–265`。 |
| 调用权重 | [源码] 使用 trace utility incidence，无调用次数和 Trace.Weight。`InstrProf.cpp:1076–1099`。 | [源码] startup 同样忽略 Trace.Weight，无 caller→callee 边。compression 可补字节相似性 utility。`BPSectionOrdererBase.inc:178–221,239–263`。 | [源码] 方向和权重作用于距离 gain，也影响密度计数。`CodeLayout.cpp:1072–1105,1271–1318`。 | [源码] first-call 去重、缺席惩罚和场景均值，无调用图 count。`orderfile_instrumentation.cc:81–104`、`orderfile_tool.py:237–265`。 |
| 时间局部性 | [源码] trace 序号指数窗表达嵌套前缀，最早序号初始化。`InstrProf.cpp:1082–1125`。 | [源码] trace 序号和累计字节窗口近似启动前缀。`BPSectionOrdererBase.inc:181–219,274–278`。 | [源码] 加权调用邻近性，无业务 phase、时间戳或前缀窗。`CallGraphSort.cpp:299–327`。 | [源码] 两阶段、各自的 phase 内位置，均分后可跨阶段重叠。`orderfile_tool.py:248–265,344–347`。 |
| 多场景 | [源码] 每条保留 trace 分配 utility，默认留出 0 或最后几条，未内建场景分层。`InstrProf.cpp:1082–1101`、`llvm-profdata.cpp:3424–3434`。 | [源码] 逐 trace，无场景键和单独留出参数，verbose 用已读 traces。`BPSectionOrdererBase.inc:181–221,394–410`。 | [源码] 输入按有向 section pair 聚合，已混合的场景无法分离。`Driver.cpp:1097–1123`。 | [源码] runs-dir 有效场景等权、场景内 runs 等权，dumps 按 run 等权。`orderfile_tool.py:237–269,397–404`。 |
| Page 和 Alignment | [源码] 32 functions/page 仅留出评估，无真实页/大小/align/padding。`llvm-profdata.cpp:3440–3458`。 | [源码] size-aware 构窗，verbose 假设顺接 16 KiB 页且无 align/ISD/padding/thunk，分区无 page-packing cost。`BPSectionOrdererBase.inc:181–214,367–412`。 | [源码] cache/距离模型默认 16×2048，近似地址按 size 累加，无文件页或 target alignment cost。`CodeLayout.h:60–73`、`CodeLayout.cpp:1271–1318`。 | [源码] 分数无页和 alignment 优化。`orderfile_tool.py:237–270,324–346`。 |
| ICF、身份和节粒度 | [源码] 生成器无目标 ICF，文件身份仅注释。链接期显式名单可命中 post-ICF 代表节。`llvm-profdata.cpp:3464–3469`、`Writer.cpp:1135–1160`。 | [源码] post-ICF，首代表符号 root，漏代表名与一对多会影响候选。`BPSectionOrderer.cpp:74–96`。 | [源码] post-ICF 的边可汇聚成同一 pair 或自边。跨 output 排除。`Driver.cpp:3510–3518`、`CallGraphSort.cpp:299–317`。 | [源码] 归一化后展开全部 target variants，无 TU 与 ICF 唯一性证明。`orderfile_tool.py:137–153,324–346`。 |
| 受控证据摘要 | — | — | — | — |
| Residual | [源码] E0 未命中节保留基础顺序。E1 显式覆盖命中节，图 rank 留给未命中节。 | [源码] F0 startup-only 未选中的节无 BP rank。BP 优先于 CDSort，无图排序 fallback。 | [源码] 无节点的节无图 rank。加显式列表时先对完整有效图排序，再覆盖部分 rank。 | [源码/UNKNOWN] 平台可用与 E1 同一叠加方式。真实 WebEngine 的 sorter mode 和 residual 采用 UNKNOWN。 |
| 受控证据摘要 | — | — | — | — |

此项证据留在受控档案。
