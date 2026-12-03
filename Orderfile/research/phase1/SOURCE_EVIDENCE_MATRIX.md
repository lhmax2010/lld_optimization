# Phase 1 源码与产物证据矩阵

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

核查日期 2026-12-02。行号以本地 `llvm-project-22.1.8.src` 为准。固定的官方 tag 指向 `ca7933e47d3a3451d81e72ac174dcb5aa28b59d1`，以下行锚文件的字节同官方 commit 文件一致。矩阵覆盖设计指定的 16 个文件，另外核对 26 个编译、链接及目标相关文件。[本地 SHA256](../../PUBLIC_ARCHIVE.md) · [Tarball 成员 SHA256](../../PUBLIC_ARCHIVE.md) · [官方 commit 文件 SHA256](../../evidence/source-provenance/official-tag-files.sha256) · [逐文件比较](../../PUBLIC_ARCHIVE.md)

## 身份和平台补丁

| 对象 | 核查结果 | 证据 |
|---|---|---|
| 本地 LLVM 22.1.8 | 目录 `/review-inputs/local`，无 Git 元数据。版本源码 `cmake/Modules/LLVMVersion.cmake:3–10`。`llvm-project-22.1.8.src.tar.xz` 167,061,596 字节，SHA256 `922f1817a0df7b1489272d18134ee0087a8b068828f87ac63b9861b1a9965888`，匹配官方发布资产 SHA256。42/42 个文件在本地目录、tar 成员、固定官方 commit 间逐字节一致。 | [官方发布](https://github.com/llvm/llvm-project/releases/tag/llvmorg-22.1.8) · [发布资产回执](../../PUBLIC_ARCHIVE.md) · [上游验证](../../evidence/source-provenance/upstream-verification.log) |
| 官方 tag 与校验方式 | Annotated tag 对象 `e013073558445169e8732e25fa86e9913bfdd24e`，GitHub API 报告 tag 签名有效。压缩包使用官方资产 digest 核验。独立验证压缩包的 detached signature 或 attestation 为 UNKNOWN。21.1.1 tarball 只重算本地 SHA256，与设计中的对照值一致。 | [官方 tag 回执](../../PUBLIC_ARCHIVE.md) · [两份本地 tarball SHA256](../../evidence/source-provenance/tarball.sha256) |
| 历史 Base `20261119.042539`，`22.1.8-1.6` | 已归档的 SRPM 提取回执记录 SHA256 `ba099e75f0c1fb49906bb0649d5fea9a642d9a01412d599e9d5f31a8392ca392`，Source0 成员名 `llvm-22.1.8.tar.gz`。spec 65、78–79、206–211 行声明源包并应用两补丁。14 个可用的部分解包文件与官方逐字节一致，其余 28 个在该提取目录未保存。原 SRPM 和 Source0 整包字节本轮未重取，实物复核为 UNKNOWN。 | [历史 SRPM 回执](../../PUBLIC_ARCHIVE.md) · [spec](../../PUBLIC_ARCHIVE.md) · [成员哈希](../../PUBLIC_ARCHIVE.md) |
| 历史补丁内容 | Patch0 的 Clang Driver、CommonArgs、Linux 段见 60–111 行。Patch1 的 hybrid/BOLT 构建链调整涉及 Clang、LLVM 及 LLD CMake，见 272–414 行。两份补丁的路径清单无 `lld/ELF/` 修改。 | [Patch0](../../PUBLIC_ARCHIVE.md) · [Patch1](../../PUBLIC_ARCHIVE.md) · [补丁路径清单](../../PUBLIC_ARCHIVE.md) |
| 两个发布 Base 的固定源码 | `20261127.134540` 对应 `61ef5d31ca91025c414c748477bef0c64ddfa67c`、`22.1.8-1.7`。`20261127.122133` 对应 `de305f2c4de2721c7aeb5a677cd0ee32c3be505c`、`22.1.8-2.3`。从 Gerrit 按两个完整 commit 只读导出。两者各 39/42 文件同官方，差异均为 `clang/lib/Driver/{Driver.cpp,ToolChains/CommonArgs.cpp,ToolChains/Linux.cpp}`，分别涉及加速路径、LTO 插件路径和 libstdc++ include 查找。所查 ELF 排序及其余 39 个文件两版均匹配。导出 spec 与已有归档逐字节相同。 | [Base RPM VCS 记录，行 14–15](../../PUBLIC_ARCHIVE.md) · [固定源码对比](../../PUBLIC_ARCHIVE.md) · [de305f2 源码差异](../../PUBLIC_ARCHIVE.md) · [61ef5d3 源码差异](../../PUBLIC_ARCHIVE.md) |
| Tizen GBS Source0 | 两个 Gerrit revision 的 `packaging/SOURCE_PROVENANCE:14–31` 均记录 Source0 SHA256 `1f5fe8da0a18255a63cde36f1570c88265bb8ffc6458deae06d04e77abc6f7d2`，GBS tag `upstream/22.1.8` 解析到同一官方 commit。该值是平台元数据声明，具体发布 SRPM 的 Source0 和 GBS 生成补丁清单仍为 UNKNOWN。 | [de305f2 SOURCE_PROVENANCE](../../PUBLIC_ARCHIVE.md) · [61ef5d3 SOURCE_PROVENANCE](../../PUBLIC_ARCHIVE.md) · [导出回执](../../PUBLIC_ARCHIVE.md) |

## 设计指定的 16 个关键文件

| 机制 | 路径与行号 | 本轮核实 |
|---|---|---|
| Orderfile 选项与布局入口 | `lld/ELF/Driver.cpp:1292–1301,1614–1616,1922–1928`，`lld/ELF/Writer.cpp:1100–1168` | Driver 读取显式文件。Writer 先求 BP 或图排序，再以 Orderfile 中的符号名更新 input section 优先级，包含缺失符号诊断。 |
| 链接参数、名字与符号 | `lld/Common/Args.cpp:75–86`，`lld/Common/Utils.cpp:15–33`，`lld/ELF/Symbols.cpp:211–220`，`lld/ELF/Writer.cpp:1131–1149` | 参数/token 和符号名辅助路径均已固定。Writer 的 Orderfile 查找直接用 `sym.getName()`。Common/Utils 的后缀辅助函数单独存在。 |
| ICF | `lld/ELF/Driver.cpp:872–879,3505–3508`，`lld/ELF/ICF.cpp:464–483,583–585` | ELF LLD 支持 `none/safe/all`，默认 `none`。证据锚定位于 ICF 执行点。 |
| ARM thunk | `lld/ELF/Arch/ARM.cpp:386–425,465–501` | ARM 分支范围与 ARM/Thumb 状态参与 thunk 判定。该行提供 WP1.2 的源码锚。 |
| CDSort 与调用图 | `lld/ELF/Driver.cpp:1188–1198,3510–3518`，`lld/ELF/CallGraphSort.cpp:247–267,342–348`，`lld/ELF/Writer.cpp:1104–1117` | `cdsort` 是 ELF LLD 选择默认值，Writer 在图非空时计算图排序，显式 BP 分支优先。 |
| Balanced Partitioning | `lld/ELF/BPSectionOrderer.cpp:65–99`，`lld/include/lld/Common/BPSectionOrdererBase.inc:155–184,380–401`，`lld/ELF/Driver.cpp:1200–1244` | 启动排序读取 Temporal PGO trace，压缩排序通过独立选项触发。 |
| CGProfile 生产 | `llvm/lib/Passes/PassBuilderPipelines.cpp:333,1667–1668,2296–2297`，`llvm/lib/Transforms/Instrumentation/CGProfile.cpp:25–45,48–100` | LLVM pipeline 有 CGProfilePass，要求可用计数生成非零边，空图跳过 IR module flag。 |
| Temporal trace 读写与离线工具 | `llvm/lib/ProfileData/InstrProfReader.cpp:491`，`llvm/lib/ProfileData/InstrProfWriter.cpp:333–355`，`llvm/include/llvm/ProfileData/InstrProfWriter.h:55`，`llvm/tools/llvm-profdata/llvm-profdata.cpp:268–275,3077–3086,3424–3437` | Trace 长度、reservoir 及 `llvm-profdata` 展示/排序入口已固定。 |

## 编译与产物辅助源码

| 机制 | 路径与行号 | 本轮核实 |
|---|---|---|
| Function sections 与 ThinLTO | `clang/lib/Driver/ToolChains/CommonArgs.cpp:937–940`，`clang/lib/Driver/ToolChains/Clang.cpp:5253–5256,6172–6177`，`clang/lib/CodeGen/BackendUtil.cpp:453,1382` | Tizen Linux triple 的 Clang 默认路径不主动注入 function sections，实际配方可以显式开启；ThinLTO 由模式选择传入。 |
| CGProfile ELF 输入格式 | `llvm/lib/MC/MCELFStreamer.cpp:338–355`，`llvm/include/llvm/BinaryFormat/ELF.h:1184`，`lld/ELF/InputFiles.cpp:785–790`，`lld/ELF/Driver.cpp:1045–1123` | ELF `SHF_EXCLUDE` 小节每条 8 字节权重加两条符号重定位。链接器在符号解析后累加具有有效输入节的边。 |
| Outliner | `llvm/lib/CodeGen/TargetPassConfig.cpp:133–148,1240–1245`，`llvm/lib/Target/ARM/ARMTargetMachine.cpp:192–194`，`llvm/lib/Target/ARM/ARMBaseInstrInfo.cpp:6516–6519`，`llvm/lib/Target/AArch64/AArch64TargetMachine.cpp:393–397` | ARM、AArch64 具备 pass。ARM 目标的默认函数选择限 M-class 且 minsize，A-profile 的板子仍需看显式覆盖及产物。 |
| Machine Function Splitting | `clang/lib/Driver/ToolChains/Clang.cpp:6237–6247`，`llvm/lib/CodeGen/TargetPassConfig.cpp:1279–1281`，`llvm/lib/CodeGen/MachineFunctionSplitter.cpp:10–17,131–161` | 22.1.8 Clang driver 仅接受 x86/AArch64 ELF 的 `-fsplit-machine-functions`。 |
| RELR | `lld/ELF/Driver.cpp:993–1006,1914–1920`，`lld/ELF/SyntheticSections.cpp:1463–1469,1786–1789` | 支持 `-z pack-relative-relocs` 或 `--pack-dyn-relocs=relr`；默认 packing 为 none。 |
| Temporal PGO 与 BOLT | `clang/lib/Driver/ToolChains/Clang.cpp:452–458`，`bolt/README.md:10–14` | Temporal 插桩要求 IR/CS PGO generation；上游 BOLT ELF 目标为 x86-64、AArch64。 |

证据等级和针对具体 Tizen 目标的结论见 [Tizen 配置矩阵](TIZEN_LAYOUT_CONFIG_MATRIX.md)。

## WP1.2 正确性证据补充

平台固定为 Base `20261127.122133` 的 `de305f2c4de2721c7aeb5a677cd0ee32c3be505c`。新增 17 个按此完整 commit 从 Gerrit 取得的辅助文件与本地 22.1.8 逐字节相同。对应 bundle 完整 revision 的无法取得项见版本矩阵。以下均为静态源码或已有产物。[新增文件哈希](../../PUBLIC_ARCHIVE.md) · [Gerrit 导出回执](../../PUBLIC_ARCHIVE.md) · [三版本证据矩阵](LLD_VERSION_DIFF_MATRIX.md)

| 证据 | 版本和源码锚 | WP1.2 核对结果 |
|---|---|---|
| C17 ThinLTO 后端和布局粒度 | 22.1.8 `lld/ELF/LTO.cpp:46–74,229–286`，`llvm/lib/LTO/LTOBackend.cpp:329–339,670–742`，`llvm/include/llvm/IR/ModuleSummaryIndex.h:1871–1889` | LLD 启用 LTO function/data sections。promotion、dead symbol 处理、internalization、import 在后端优化和 CGProfile 前。现有 ARMv7l 双 TU 夹具确认带 promotion suffix 的精确匹配。 [分析](WP1.2_CORRECTNESS.md#匹配与失效) |
| C18 CGProfile 元数据和 ELF | 22.1.8 `llvm/lib/Transforms/Instrumentation/CGProfile.cpp:25–100`，`llvm/lib/Target/TargetLoweringObjectFile.cpp:149–192`，`llvm/lib/MC/MCELFStreamer.cpp:318–355`，`lld/ELF/InputFiles.cpp:785–807` | 按 IR 函数对累加。ELF 以 64 位权重和两条符号引用编码。现有 FFmpeg 89 条记录原始权重和为 305，46 条未定义 callee 有自身 DSO 同名候选。 [流转](CGPROFILE_DATA_FLOW.md) · [逐边记录](../../PUBLIC_ARCHIVE.md) |
| C19 排序与过滤 | 22.1.8 `lld/ELF/Driver.cpp:1097–1123,1188–1244,3510–3518`，`lld/ELF/CallGraphSort.cpp:237–273,276–347`，`lld/ELF/Writer.cpp:1104–1168,1173–1262` | Driver 聚合链接后节对；CDSort 去除 cross-output、zero、自边，Writer 逐 ISD 落地。BP 优先于 CDSort，显式名单覆盖实际选中的 rank；`--print-symbol-order` 属 HFSort 分支。 [排序](WP1.2_CORRECTNESS.md#排序优先级及-isd) |
| C20 函数变换和保留条件 | 22.1.8 `lld/ELF/Symbols.cpp:292–324`，`lld/ELF/LinkerScript.cpp:552–562,719–731`，`lld/ELF/ICF.cpp:539–569`，`llvm/lib/CodeGen/MachineOutliner.cpp:905–929,1104–1122`，`llvm/lib/CodeGen/TargetLoweringObjectFileImpl.cpp:1091–1132` | 精确名存在、定义存活和排版可移动性需分别记录。ICF alias 归并 representative，outliner 和 MFS 片段有不同符号/节归属。 [分类规格](ORDERFILE_VALIDATOR_SPEC.md#匹配分类) |
| C21 ARM32 | 22.1.8 `lld/ELF/Arch/ARM.cpp:386–491`，`lld/ELF/Writer.cpp:1222–1245,1518–1551`，`lld/ELF/Relocations.cpp:1937–2016,2139–2202` | 中插依据 ISD 与 spacing；thunk 依据重定位实际目标和 state。Gerrit 样本仅核对源码，真实 WebEngine 的 ISD 和 thunk 变化仍 UNKNOWN。 [计算口径](WP1.2_CORRECTNESS.md#arm32-中插和-thunk) |
| 受控证据摘要 | — | — |

## WP1.3 原生算法证据补充

此项证据留在受控档案。

| 证据 | 路径与行号 | 等级与核查结果 |
|---|---|---|
| C23 CDSort 输入及目标 | `lld/ELF/CallGraphSort.cpp:279–347`，`llvm/lib/Transforms/Utils/CodeLayout.cpp:1057–1125,1129–1244,1250–1318,1337–1373`，`llvm/include/llvm/Transforms/Utils/CodeLayout.h:60–73` | 源码。加权跳转的估计距离与密度 miss proxy 共同决定双方向链拼接的 gain，输出密度排序的链。复杂度及模型边界见主报告。 |
| C24 BP 分区内核 | `llvm/include/llvm/Support/BalancedPartitioning.h:54–98,165–191`，`llvm/lib/Support/BalancedPartitioning.cpp:79–165,167–301,304–335` | 源码与推导。二部 utility graph、按节点数初始平分、uniform log-gap、带独立跳过的交换、递归 bucket；运行时间依赖 incidence 数、迭代和深度。 |
| C25 Offline BP | `llvm/include/llvm/ProfileData/InstrProf.h:427–442`，`llvm/lib/ProfileData/InstrProf.cpp:1071–1125`，`llvm/tools/llvm-profdata/llvm-profdata.cpp:3409–3471` | 源码。按 trace 索引构窗，忽略 Trace.Weight，默认剔除全局 outlier utility。输出解析名，TU 来源以注释记录。32 functions/page 仅为留出评分。 |
| C26 Link-time BP | `lld/ELF/BPSectionOrderer.cpp:28–100`，`lld/include/lld/Common/BPSectionOrdererBase.inc:77–149,159–293,295–419` | 源码。Post-ICF 首代表根名，实际 section bytes 进前缀窗，分区 cost 按节点。独立压缩阶段用字节相似性 utility。Verbose 使用 16 KiB 顺接模型，非最终布局/实测。 |
| C27 Replay 信息边界 | `lld/ELF/MapFile.cpp:55–75,150–213`，`lld/ELF/Writer.cpp:341–352,1173–1262`，`BPSectionOrdererBase.inc:346–419`，`lld/ELF/CallGraphSort.cpp:247–273,342–347` | 源码、产物与推导。Map 有实际 placement，无 BP 成员标签、rank 或一般 ISD 边界。Verbose 仅汇总，symbol order 仅 HFSort。一般不能精确逆推 BP 成员。 [可行性](BP_REPLAY_FEASIBILITY.md) |
| 受控证据摘要 | — | — |

## WP1.4 AutoFDO 及原始采样证据

此项证据留在受控档案。

| 证据 | 路径、行号或产物 | 核查结果 |
|---|---|---|
| C29 M1 采样与解码 | Tizen `workflow/board/collect.sh:21–32`，三份 既有先导实验 `perf.data` 与现存 `perf.script`，raw SAMPLE/映射/生命周期记录数、SHA、event attr 见证据。 | **配置/产物。** 硬件 cycles 固定周期、IP/TID/TIME、MMAP2、Build ID 和 lifecycle 有证据。旧投影无 TIME。135,505 条原始样本可一一核对解码条数。无采获的 callchain、branch stack 或 AUX 的字段/记录证据。 [采集脚本](../../PUBLIC_ARCHIVE.md) · [解码计数](../../PUBLIC_ARCHIVE.md) |
| C30 增强 profgen IP 处理 | `llvm/tools/llvm-profgen/IPPerfReader.cpp:98–184,186–235,302–344,394–423`，`ProfileGenerator.cpp:280–323,371–434,487–510,570–589`，`IPQualityReport.cpp:665–687,795–818`；M1 `workflow/afdo_wf/profgen.py:7–37,57–89` 和六份质量报告。 | **源码/配置/产物。** Text schema、映射校验、覆盖和 DWARF 失败分类可复核；extbinary 聚合保留函数与源码位置权重。解码出 0 条已编码 loss 记录，现有转换报告的丢样完整性/分母 UNKNOWN。 [质量报告索引](../../PUBLIC_ARCHIVE.md) |
| C31 Clang 与 LLD | 22.1.8 `clang/lib/CodeGen/BackendUtil.cpp:862–869,916–918`，`llvm/lib/Passes/PassBuilderPipelines.cpp:1099–1155,1667–1668`，`llvm/lib/Transforms/Instrumentation/CGProfile.cpp:48–94`，`lld/ELF/Driver.cpp:3503–3518`；既有先导实验 M1 `workflow/afdo_wf/consumption.py:61–83` 和 `docs/workflow/m1/05_m1_board_e2e.md:833–847`。 | **源码/产物。** M1 实际消费 profile，两个 DSO 有 1,959/70 条正数 AppliedSamples。89 条现存 CGProfile 输入来自 AFDO 对象，不代表原始动态边或实际 CDSort 布局。 [消费档案](../../PUBLIC_ARCHIVE.md) · [CGProfile 逐步证据](CGPROFILE_DATA_FLOW.md) |
| 受控证据摘要 | — | — |
| C34 范围覆盖和重复性 | 匹配 Build ID/ELF SHA，perf/ELF 既有文件的静态比对。 [ELF 身份](../../PUBLIC_ARCHIVE.md) · [范围覆盖](../../PUBLIC_ARCHIVE.md) · [重复性](../../PUBLIC_ARCHIVE.md) | **产物/推导。** Thumb codec 3 次并集范围 247/5,578 和 189,040/3,327,354 B；跨 run 首次观测差异可量化。AArch64 小样不同事件不可归并。真实 startup 召回、动态边及页缺失为 UNKNOWN。 |

## WP1.5 结项决策的证据索引

重用 WP1.1 基线及 C17–C34 的来源和等级。WP1.5 核对现存 oracle 与固定源码中的测试预期，新增决策和计划为 **[方案]**。现存夹具的结果与下一阶段拟执行的测试各自绑定。[结项报告](PHASE1_FINAL_REPORT.md) · [决策矩阵](WP1.5_TECHNICAL_DECISION.md) · [计划](PHASE2_EXECUTION_PLAN.md)

| 决策证据 | 原始路径或行号 | 复用范围 |
|---|---|---|
| 受控证据摘要 | — | — |
| C36 原生 A/B/E/F 的 fixture | `lld/ELF/Options.td:139–159,480`，`Writer.cpp:1104–1168`；`lld/test/ELF/bp-section-orderer.s:5–33,59–70`，`symbol-ordering-file-cgprofile-conflicts.s:1–38`，`arm-symbol-ordering-file.s:5–29`。 | **源码。** BP fixture 为 AArch64，含原生 Temporal proftext 与正负向断言，可作为参考。ARMv7l 对照需同架构的最小输入。本轮未执行这些测试。 [BP fixture](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/test/ELF/bp-section-orderer.s#L5) |
| C37 BP/页/thunk 的推导边界 | C21/C23/C26–C27。 `lld/ELF/MapFile.cpp:150–213`，`lld/include/lld/Common/BPSectionOrdererBase.inc:346–419`，`Writer.cpp:1173–1262,1518–1551`。 | **源码/推导。** 限制 J0/J1，支持静态 file/VA page、padding、thunk 观测。产品收益、成员和成本模型另需目标证据。 [重放](BP_REPLAY_FEASIBILITY.md) · [技术缺口](LLVM_OPTIMIZATION_GAP_ANALYSIS.md) |
| 受控证据摘要 | — | — |

## Phase 2 结项增量与实物索引

| 证据 | 版本、路径及原始记录 | 等级及适用范围 |
|---|---|---|
| C39 Validator v0 | 冻结 v0a/v0b manifest、CLI 输出、既有 Native/ThinLTO/Promotion ELF 及 Map；22.1.8 `llvm/lib/Transforms/Utils/FunctionImportUtils.cpp:143–159,309–323`，见 C35。 | **源码/产物/推导。** v0a 42 个冻结输出和 v0b 70 个复跑输出逐字节一致。真实 promotion 需要模块 hash 和实物关联。Phase 0 字节去重使用派生输入验证。 [v0 结项](../phase2/VALIDATOR_V0_REPORT.md) |
| C40 CDSort、显式优先级、ISD、ARM32 Thunk | Tizen LLVM/LLD 22.1.8 二进制及 G0 hash；固定源码 `lld/ELF/Writer.cpp:1104–1168,1173–1262,1518–1551`；2.2a 同对象 argv、Map、重定位、ICF/GC、阈值控制及最终 ELF。 | **源码/产物/推导，L0。** 显式命中保序，残余 CDSort 生效，跨 ISD 端点保持域；压力夹具移除 1 条 range thunk、保留 interworking，.text −12 B，整个 executable PT_LOAD 页数不变。产品图、尺寸和真机效果 UNKNOWN。 [2.2a 实物及结论](../phase2/PHASE2_2A_REPORT.md) |
| C41 Offline / Native Temporal BP | 22.1.8 `llvm/lib/ProfileData/InstrProf.cpp:1071`、`lld/ELF/BPSectionOrderer.cpp:67–100`、`lld/ELF/Writer.cpp:1104–1120`；2.2b 的同一 indexed profile、ET_REL、E1/F0 argv/ELF/Map 和日志。 | **源码/产物/推导，L0。** E0/E1 精确 3/5，Native 启动汇总 3 节/12 B。固定启动范围 4K/64K 均为 2/2。16 KiB 模型和实际页访问分列。真实 raw、逐节内部 rank、一般 membership 与真实收益 UNKNOWN。 [2.2b 实物及结论](../phase2/PHASE2_2B_REPORT.md) |
| C42 ARM32 profile archive 的生成、打包和 ABI | 22.1.8 `compiler-rt/CMakeLists.txt:73`、`compiler-rt/cmake/config-ix.cmake:844–849`、`compiler-rt/lib/profile/CMakeLists.txt:175–193`；Tizen de305f2 `llvm.spec:186–190,465–469,1025–1029`。官方 `compiler-rt-22.1.8-{1.6,2.3}.armv7l` manifest、archive SHA、nm、ELF 属性。 | **源码/配置/产物。** 两个 RPM 均发布旧布局 ARM archive，定义 timestamp hook。全部成员 ARM EABI5，属性符合 softfp 探测的基础调用约定。保留 sysroot 的 1.6 Clang 源码 revision 与 1.6 RPM 对上，RPM DB 确认缺包。 [RPM/ABI 回执](../phase2/ARM32_TEMPORAL_RUNTIME_GAP.md#静态归因) |
| C43 ARM32 profile archive 的选择和运行门禁 | 22.1.8 `clang/lib/Driver/ToolChain.cpp:685–693,786–812,1023–1033,1314–1319`、`ToolChains/Clang.cpp:452–457`、`compiler-rt/lib/profile/InstrProfiling.c:21–31`、`InstrProfilingMerge.c:129–136`；2.2b `driver-pinned-ld` argv 和回执。 | **源码/配置/命令实物；运行方案。** per-target 名字是没有找到任一路径时的打印候选，驱动支持实际发布的旧布局。补库后的选中、ARM32 链接、执行和真实 raw 验证保持 BLOCKED，T0–T3 另行验收。 [最小端到端方案](../phase2/ARM32_TEMPORAL_RUNTIME_GAP.md) |
| C44 真实 FFmpeg 的 Phase 3 路径 | 历史 既有先导实验 M1 `docs/workflow/m1/05_m1_board_e2e.md:833–884`，`workflow/packages/ffmpeg/inputs.toml:1–29`，C31/C34 的 AppliedSamples 与对象证据。 | **产物/推导；后续为方案。** 可选 FFmpeg 8.0.1 ARMv7l 为首个真实目标。已有 AFDO 整体真机比较，单独 CDSort 没有现场证据。 [主路径和角色](../phase2/PHASE3_EXECUTION_PLAN.md) |
