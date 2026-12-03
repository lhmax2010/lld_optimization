# WP1.2 CGProfile 到 LLD CDSort 的数据路径

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

源码行号对应 LLVM `llvmorg-22.1.8`（`ca7933e47d3a3451d81e72ac174dcb5aa28b59d1`）。Tizen Base `20261127.122133` 的源码 revision 为 `de305f2c4de2721c7aeb5a677cd0ee32c3be505c`。本链路相关 ELF 和 LLVM 后端文件可与本地 22.1.8 对照。[WP1.1 源码身份](SOURCE_EVIDENCE_MATRIX.md) · [WP1.2 新增 17 个关键文件哈希](../../PUBLIC_ARCHIVE.md)

## 从优化器到原生对象

| 阶段 | 实际调用与过滤 | 源码 |
|---|---|---|
| Native 优化 | `PipelineTuningOptions::CallGraphProfile` 初始化为 true。Clang BackendUtil 用 integrated assembler 条件设置该值。优化 pipeline 在 GlobalDCE 及可选 MergeFunctions 之后注册 `CGProfilePass`，并用 `!LTOPreLink` 控制。Clang 的独立 LTO 配置也设置这个 PTO 项。 | `llvm/lib/Passes/PassBuilderPipelines.cpp:320–335,1654–1672`，`clang/lib/CodeGen/BackendUtil.cpp:916–918,1380–1382` |
| ThinLTO pre-link 和联合索引 | ThinLTO pre-link 默认执行简化 pipeline。普通 ELF LLD 内建 LTO 从 bitcode 输入收集符号解析数据，建立联合索引和 import/export 决策，记录 prevailing、native 可见性和动态导出等条件。`--lto-sample-profile` 可设置后端的 SampleProfile。 | `PassBuilderPipelines.cpp:1803–1825`，`lld/ELF/LTO.cpp:104–127,229–286`，`llvm/lib/LTO/LTO.cpp:2013–2069` |
| ThinLTO 后端 | `thinBackend` 按顺序 rename/promote、删除已判死的定义、finalize、internalize、import，再 opt/codegen。后端的默认 post-link pipeline 执行 simplification 和优化，后者可注册 `CGProfilePass(/*InLTO=*/true)`。ELF LLD 构造的 LTO Config 保留 CGProfile 默认值。自定义 pipeline、O0 的早退路径和 codegen-only 路径需要独立确认。生成的原生 LTO 对象回到 LLD 的解析和 section 初始化流程。 | `llvm/lib/LTO/LTOBackend.cpp:277,329–339,635–640,670–742`，`PassBuilderPipelines.cpp:1667–1668,1900–1928`，`lld/ELF/Driver.cpp:2704–2717,3310–3329` |
| 生成有向 IR 边 | 跳过声明、无 entry count 和 entry frequency 为 0 的 caller。没有 `getBlockProfileCount` 的基本块也跳过。直接调用以该块的计数为权重；间接调用取至多 8 个 `IPVK_IndirectCallTarget` 项，用 `InstrProfSymtab` 映射。跳过零权重、无法解析、被 TTI 判定不 lowering 为 call、DLL import 的 callee。同一 IR 函数对用 `SaturatingAdd` 合并；空边集时不写 module flag。 | `llvm/lib/Transforms/Instrumentation/CGProfile.cpp:25–45,48–100` |
| IR metadata 到 ELF | `CG Profile` module flag 储存 `(Function, Function, i64)`。AsmPrinter 模块尾部调用 TargetLoweringObjectFileELF，取最终 MC symbol；已经消失导致的空端点、DLL import 会再过滤。ELF streamer 为每条边写 8 字节无符号权重，在同一记录偏移写两条 `BFD_RELOC_NONE`，依次指向 from/to。临时已定义符号改用 section 起始符号。无边时无此节。 | `llvm/lib/CodeGen/AsmPrinter/AsmPrinter.cpp:2815`，`llvm/lib/CodeGen/TargetLoweringObjectFileImpl.cpp:307–367`，`llvm/lib/Target/TargetLoweringObjectFile.cpp:149–192`，`llvm/lib/MC/MCELFStreamer.cpp:298–302,318–355,376` |

**边语义。** IR 程序计数基于 profile、BFI 和当前优化后的调用形态。采样导入可间接产生这些计数；IR 边的权重无法还原原始采样轨迹或最终指令地址。MachineOutliner 之后生成的 helper call 不会由先前的 IR CGProfilePass 补记。证据见 `CGProfile.cpp:64–94`、`llvm/lib/CodeGen/TargetPassConfig.cpp:1240–1245`、`MachineOutliner.cpp:1104–1122`。

## 从 ELF 到排版

1. **登记输入和消费时点。** `.llvm.call-graph-profile` 使用 `SHT_LLVM_CALL_GRAPH_PROFILE=0x6fff4c09`、`SHF_EXCLUDE`。最终链接的 ObjFile 初始化保存索引并从普通节集合丢弃它。`-r` 保留该类输入节供最终链接处理，Writer 的 `-r` 路径跳过 section 排序。Driver 在 LTO 对象解析、GC、script 输出节分配和 ICF 后读取调用图。最终 DSO 缺少该节符合这个消费路径。证据见 `llvm/include/llvm/BinaryFormat/ELF.h:1184`、`lld/ELF/InputFiles.cpp:785–807`、`Driver.cpp:3324–3329,3445–3453,3478–3518`、`Writer.cpp:1298–1308`。
2. **选择来源和检查格式。** Driver 使用最后一个 `--call-graph-profile-sort=`，默认 `cdsort`，支持 `hfsort/none`；`--no-call-graph-profile-sort` 映射为 `none` 并跳过读取。若有 `--call-graph-ordering-file` 则读显式文本，替代对象图；文本格式是 `from to uint64_count`，缺失及不适用符号有诊断。对象图用 `sh_info` 找 REL/RELA/CREL，按重定位记录顺序取 symbol index。没有任何索引时告警并跳过，索引数与权重数非 2:1 时 fatal，超界索引 fatal。原生 producer 保证两条索引与权重记录同偏移；Driver 这里依赖顺序和计数。证据见 `lld/ELF/Options.td:138–145`、`Driver.cpp:1008–1042,1045–1106,1188–1198,3510–3518`、`InputFiles.h:103–107`。
3. **按链接后的符号归并。** `ObjFile::getSymbol` 取符号解析后的对象；两端须是 `Defined` 且 section 可转为 `InputSectionBase`。仅共享库 import、未定义、绝对和纯输出节符号往往无法组成有效输入节对。ICF 重指向 canonical section，原先不同的符号边可合并到同一个有向 section 对或变成自边。不同对象的记录按相同 section 对用 `uint64_t +=` 汇总。此读取器本身没有 `isLive()`、可执行区或同 ISD 检查。GC 死节不进入 Writer 的 ISD；如果两端都没有 output parent，后续的相等比较仍可能通过。这类节点不构成实际排版证据。证据见 `Driver.cpp:1097–1123`、`InputSection.cpp:236–246`、`ICF.cpp:539–569`、`LinkerScript.cpp:552–562,1002–1017`。
4. **CDSort 二次过滤及生效。** Writer 只有在 BP 分支未选中且 `callGraphProfile` 非空时才计算图排序。CDSort 先排除 output section 不同和权重为 0 的边；遇到自边仍可创建节点，随后跳过该 call edge。剩余边追加到 `callCounts`，目的节点累计入边权重；由于 profile 没有 callsite 地址，使用 `(fromSize + 1) / 2` 作为源节内的位置。算法返回 section rank；同一 output section 内跨 ISD 的边可进入图，但 Writer 逐 ISD 执行排名，无法将两段直接换位。存在一张非空输入图、生成有效边、产生可见位置变化是三项独立检查。证据见 `lld/ELF/CallGraphSort.cpp:276–347`、`llvm/lib/Transforms/Utils/CodeLayout.cpp:1457–1487`、`lld/ELF/Writer.cpp:1104–1117,1172–1245,1247–1262`。
5. **诊断限度。** `--print-symbol-order` 实际写文件的实现位于 `CallGraphSort::run`，即这版的 HFSort/C³ 路径。CDSort 走独立的 `computeCacheDirectedSortOrder`，该分支没有对应输出；BP 也不会经由该诊断。该文本无法作为 CDSort 或 BP 采用的证明。证据见 `CallGraphSort.cpp:237–273,279–347`、`Writer.cpp:1104–1117`。

## FFmpeg 8.0.1 ARMv7l 的现有记录

沿用 WP1.1 锁定的 AutoFDO pilot 既有先导实验。AFDO 的 8 个对象含 89 条正权重记录和 178 条 `R_ARM_NONE`，两套对照各 0/8。原始记录权重合计 305。同对象内可见的 12 条边连接互不相同的可执行 input section，权重合计 15。另有 77 条的 callee 在该输入对象中为 `UND`。本轮只读比较了已配对 AFDO DSO 调试文件的 `.symtab` 已定义 `FUNC` 精确名，记录跨对象候选。[WP1.1 对象与哈希](../../PUBLIC_ARCHIVE.md) · [原始权重及端点](../../PUBLIC_ARCHIVE.md) · [配对 DSO build ID](../../PUBLIC_ARCHIVE.md)

| 端点类别 | 条数 | 权重和 | 证据限度 |
|---|---:|---:|---|
| 两端在同一对象的独立可执行节 | 12 | 15 | 可在链接前核实；GC、ICF、output section 与实际 linker 仍可改变结论。 |
| 输入 callee 为 UND，关联 DSO 有精确 FUNC 候选 | 46 | 219 | 包括 `av_frame_ref → av_buffer_unref`，权重 60。候选证明名字在相应调试符号表存在，符号绑定和最终 section pair 仍待核实。 |
| 输入 callee 为 UND，仅另一支 DSO 有精确 FUNC 候选 | 28 | 67 | 如 libavcodec 对象指向 `av_frame_ref`。若解析为另一已链接 DSO 的 `SharedSymbol`，会被 `Defined` 检查拒绝；仅靠名字不能判定实际解析。 |
| 输入 callee 为 UND，两份 DSO 均无精确 FUNC 候选 | 3 | 4 | 可能涉及其余依赖或符号演化，原因 UNKNOWN。 |
| 合计 | 89 | 305 | 均为 8 个对象的原始记录，最终可用边数量及权重 UNKNOWN。 |

[逐边比对及候选数量](../../PUBLIC_ARCHIVE.md) · [可核对汇总](../../PUBLIC_ARCHIVE.md)

未获得 FFmpeg pilot 的完整最终 linker argv、链接输入解析和 map，也未取得 WebEngine 的对应 native/ThinLTO 输入图。两项目的最终有效边、实际采用 CDSort 及变化量维持 `UNKNOWN`。[开放问题 O3](OPEN_ISSUES.md)

**Phase 2.1a 只读补证。** 配对 AFDO DSO 的最终 `.dynsym` 中，28 条 peer-only 边的 callee 均为 `UND`，另外三条两份 debug 符号表均无定义的边也为 `UND`。同 DSO 的 46 条候选中，32 条在最终动态符号表为 `DEF`，14 条不在 dynsym。该 DSO 的 31 条 UND 直接证实最终产物仍需要外部定义；如果在固定 LLD 进图时解析为 SharedSymbol/Undefined，`Driver.cpp:1111–1114` 不接受。完整链接输入、实际 linker 及最终权重仍待证。[逐边状态](../../PUBLIC_ARCHIVE.md) · [Build ID 与 SHA](../../PUBLIC_ARCHIVE.md)
