# WP1.2 Orderfile Correctness Analysis

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**验收结论：建议 PASS_WITH_OPEN_ISSUES。** WP1.1 已由用户验收。本轮锁定平台 LLD 22.1.8 的匹配、优先级、CGProfile 和 ARM32 排版路径，并提交 Validator 规格。两个 WebEngine bundled LLD 的实际版本及内嵌 revision 已核实，精确源码树仍为 `UNKNOWN`。本轮只读取现有源码、配置和产物。[设计 v1.2 §3](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L102) · [CGProfile 调用链](CGPROFILE_DATA_FLOW.md) · [版本对照](LLD_VERSION_DIFF_MATRIX.md) · [Validator 规格](ORDERFILE_VALIDATOR_SPEC.md)

## 匹配与失效

下列源码行号对应平台 `de305f2c4de2721c7aeb5a677cd0ee32c3be505c` 所核查的 LLVM 22.1.8 实现，对比基准为 `llvmorg-22.1.8`。实际 WebEngine 的最终输入状态单列开放问题。[平台源码](../../PUBLIC_ARCHIVE.md) · [新增平台关键文件](../../PUBLIC_ARCHIVE.md)

| 条件 | 匹配与失效行为 | 证据 |
|---|---|---|
| 解析和精确匹配 | `getLines` 按换行切分、trim、忽略空行和首字符 `#` 的注释。尾部内联注释会成为精确名字的一部分。同一输入名字保留首条，默认告警。最后一个 `--symbol-ordering-file` 生效。Writer 对全局表及每个对象的 local symbol 比较 `sym.getName()`，无自动反混淆、根名或文件限定键。多个 TU 的同名 local 均可能赋同一 rank；相同 rank 的 input section 比较器无次级 key。 | `lld/Common/Args.cpp:75–86`，`lld/ELF/Driver.cpp:1292–1301,1614–1615,1922–1928`，`lld/ELF/Writer.cpp:1130–1168,1190–1192` |
| ThinLTO promotion/renaming | 联合索引提前确定跨模块导入和导出。后端对需要全局化的原 local 生成 `<name>.llvm.<suffix>`，再执行 dead symbol 处理、internalization、import 和优化。旧名字可缺失，或碰巧精确命中另一 TU 的同名函数。一个根名对应多个候选时须保留歧义。 | `llvm/lib/LTO/LTO.cpp:2013–2069`，`llvm/lib/LTO/LTOBackend.cpp:670–742`，`llvm/lib/Transforms/Utils/FunctionImportUtils.cpp:143–159,309–323`，`llvm/include/llvm/IR/ModuleSummaryIndex.h:1871–1889` |
| Internalization、inline、dead 和 clone | Internalization 改 linkage。保留同样名字及独立节的 local 仍可匹配。旧名即使存在也可能已经对应另一 clone 或仅部分函数范围；若定义被删除或完全内联，Validator 要靠阶段性 IR、优化备注或已有 DWARF 确认原因。 | `llvm/lib/Transforms/IPO/FunctionImport.cpp:1795–1842,1861–1868`，`llvm/lib/Passes/PassBuilderPipelines.cpp:1654–1668,1914–1928`，`lld/ELF/Writer.cpp:1153–1160` |
| Archive、COMDAT、GC 与 script | Orderfile 在 Writer 给已有 input section 排序，无法令 archive member 被抽取、选择另一个 COMDAT 或作为 GC root。GC 和 script 先决定实际节集合。Writer 可对遇到的死节标记名字存在并发 discarded 告警，但无可移动成员。target 未保留某名字时可只见 missing，无法从告警唯一反推 GC/COMDAT。 | `lld/ELF/Driver.cpp:3310–3329,3366–3375,3445–3453,3478–3518`，`lld/ELF/MarkLive.cpp:328–395,411–425`，`lld/ELF/LinkerScript.cpp:552–562,719–731`，`lld/ELF/Symbols.cpp:292–324` |
| ICF 与共享输入节 | ICF 在排版前把 global/local `Defined::section` 重指向 canonical section，并记录 folded。Orderfile 中折叠符号仍可能精确命中，代表节取所有命中中的最高优先级；共享同一 input section 的非 ICF 函数也只能一起移动。多个名字一节时不承诺这几个名字之间的内部顺序。共同地址要结合 ICF 日志、输入节和 aliases 证据判因。 | `lld/ELF/ICF.cpp:539–569`，`lld/ELF/InputSection.cpp:1368–1382`，`lld/ELF/Writer.cpp:1135–1160`，`lld/test/ELF/symbol-ordering-file-icf.s:1–20` |
| MachineOutliner | 代码生成期建立 local `OUTLINED_FUNCTION_...` helper，并替换候选序列为调用。父函数符号仍可能精确匹配，热路径的一部分已移到另一节。helper 名含生成编号，跨构建不能据名字假定相同身份；先前 IR CGProfile 不补记这批调用。22.1.8 ARM 默认函数选择限 M-class 且 minsize；显式覆盖和实际产物以目标证据为准。 | `llvm/lib/CodeGen/MachineOutliner.cpp:905–929,1104–1122`，`llvm/lib/CodeGen/TargetPassConfig.cpp:1240–1245`，`llvm/lib/Target/ARM/ARMBaseInstrInfo.cpp:6516–6519` |
| Function sections 和 splitting | ELF LLD 的 bitcode 后端显式设置 function/data sections。实际独立节还需看 native 对象、汇编、组或显式节。机器函数拆分后，入口名只给其所在节 rank；cold 片段通过其独立的节和符号建立映射。22.1.8 ELF 冷节实现使用 `.text.split.` 等目标实际命名，可能有 `.cold` 符号。显式 `-fsplit-machine-functions` 的 Clang driver 入口只支持 x86/AArch64 ELF；ARMv7l 的 `.text.hot.*` 或 `.text.unlikely.*` 也可体现函数级 hotness，不能仅凭前缀认定 MFS。 | `lld/ELF/LTO.cpp:46–74`，`clang/lib/Driver/ToolChains/Clang.cpp:6237–6247`，`llvm/lib/CodeGen/MachineFunctionSplitter.cpp:131–207`，`llvm/lib/CodeGen/TargetLoweringObjectFileImpl.cpp:1091–1132`，`llvm/lib/CodeGen/MachineBasicBlock.cpp:61–76` |

Writer 会在验证节是否能赋 rank 前标记名字存在。absolute、undefined、shared、synthetic 和 discarded 等需要独立状态。可被 LLD 设置顺序的 data section 也不能纳入 WebEngine 可排序代码覆盖。源证据见 `Writer.cpp:1135–1168`、`Symbols.cpp:292–324`。

此项证据留在受控档案。

## 排序优先级及 ISD

| 输入 | 平台 22.1.8 行为 |
|---|---|
| 显式 BP + 对象调用图 | startup 或 compression BP 任一打开即进入 BP 分支，优先于调用图。即使读取了对象图并选了 CDSort，BP 分支结果为空也没有 CDSort fallback。`--bp-startup-sort=function` 需要 `--irpgo-profile`。 |
| 无 BP + 对象调用图 | sorter 非 none 且累计图非空时，按 LLD 的调用图模式生成 rank，默认 CDSort。未形成 map 时保持无图 rank。 |
| 上述任一 + 显式 Orderfile | 先求 BP/CG rank，再把显式名字的 section priority 向前覆盖；同一节用最小 rank。未被显式名单覆盖的 input section 保留 BP 或 CG rank。优先级作用在可排序域内。 |
| 显式文本 call graph | `--call-graph-ordering-file` 替换对象图输入。与 `--symbol-ordering-file` 或有效 BP startup/compression 组合触发 Driver 冲突诊断。 |

源码见 `lld/ELF/Driver.cpp:1188–1244,1922–1928,3510–3518`、`lld/ELF/Writer.cpp:1104–1168`、`lld/include/lld/Common/BPSectionOrdererBase.inc:414–419`。其中排序器为 `CGProfileSortKind`（`cdsort/hfsort/none`）。BP 从每个活、非折叠、有内容的候选节选一个代表符号，`getRootSymbol` 对 `.Tgm`、`.llvm.`、`.__uniq.` 归一化。同一根名可能映射多个候选。该机制与 Writer 的精确名不同，`llvm-profdata order` 的文件身份注释也会被 `getLines` 忽略。源码见 `lld/ELF/BPSectionOrderer.cpp:65–100`、`lld/Common/Utils.cpp:17–21`、`BPSectionOrdererBase.inc:178–205`、`llvm/tools/llvm-profdata/llvm-profdata.cpp:3424–3451`。

**可排序域由实际输出节中的 InputSectionDescription（ISD）决定。** linker script 先匹配 input section，Writer 逐个 ISD 将 ranked sections 按优先级放入。不同 output section 或同一 output section 的不同 ISD 无法用 Orderfile rank 交换成员；对象调用图在 CDSort 中只筛相同 output section，可能接受跨 ISD 边作为算法输入。显式 SECTIONS 仍可对其 ISD 内的对象排序；`.init/.fini` 跳过，缺省 script 的 init/fini arrays 和 ctors/dtors 等可再排序。SHF_LINK_ORDER、spilling/INSERT 等后处理需要据最终 map 校验。证据见 `lld/ELF/LinkerScript.cpp:552–562,719–752,1002–1017`、`lld/ELF/Writer.cpp:1173–1330,1431–1467,1522–1551`，以及 `lld/test/ELF/linkerscript/symbol-ordering-file.s` 的静态测试预期。

## ARM32 中插和 thunk

- **中插条件。** 以当前 executable output section 下的单个 ISD 为单位，须有 ranked section、非零 thunk spacing，且 ISD input section 尺寸求和 `>= spacing`。未排序节依原 ISD 次序累加，到第一个严格超过未排序字节半数的节前插入 ranked block。条件不满足时从 ISD 开头插入。Thumb J1/J2 路径 spacing 为 `0x1000000 - 0x30000`，旧编码为 `0x400000 - 0x7500`。能力来自输入 ARM attributes。全 DSO 的 `.text` 大小无法判定该分支。证据见 `Writer.cpp:1173–1192,1222–1245`、`Arch/ARM.cpp:431–463`、`InputFiles.cpp:165–185`；`lld/test/ELF/arm-symbol-ordering-file.s:5–29` 给出小、大、非可执行三种预期。
- **实际分支范围和 interworking。** 以每条重定位、ARM/Thumb 状态、加数、PLT 和 BLX 能力为准。源码检查的有符号 offset 位数分别为 ARM 26、Thumb conditional 21、Thumb 普通跳转与调用按 J1/J2 为 25 或 23。目标地址的 Thumb 位不参与距离。短距离的状态切换也可能要求 thunk。证据见 `Arch/ARM.cpp:386–491`。
- **地址收敛及副作用。** Writer 先 assign addresses，随后迭代生成/复用 thunk、重新分配地址、处理 spilling；ARM exidx 和 SHF_LINK_ORDER 内容需按依赖的布局处理。改变顺序可减少或增加 range-extension thunk，影响 `.text`、间距、padding、页分布、unwind 范围和实际调用路径。目前缺真实 WebEngine 匹配 map、relocations 和 exidx 对照，方向及大小为 `UNKNOWN`。证据见 `Writer.cpp:1518–1568,2133–2153`、`lld/ELF/Relocations.cpp:1937–2016,2139–2202`、`lld/ELF/SyntheticSections.cpp:4114–4187`。

## WP1.3 准入建议

建议在单独批准后开展 WP1.3 静态算法比较。以已锁定的 22.1.8 源码为共同比较对象，先区分 Orderfile 加对象 CDSort、BP 单分支、Temporal trace 转列表及 BOLT 后链接布局的输入与输出。保留 FFmpeg 89 条记录为输入格式和筛选证据，WebEngine 采用哪条路径、两个 bundled LLD 的实现差异保留 `UNKNOWN`。真实产品归因前先关闭 O1–O4、O8 和相关产物缺口。尚无实验 G0 授权，本工作包未进入 WP1.3。[开放问题](OPEN_ISSUES.md)
