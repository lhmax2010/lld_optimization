# WP1.2 Orderfile Validator 规格

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

状态为拟议，待批准后实现。参考平台为 Tizen LLVM/LLD 22.1.8 `de305f2c4de2721c7aeb5a677cd0ee32c3be505c`。其他 linker 的版本特定规则要求先核对准确源码身份和适用语义。[设计 v1.2 §7](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L312) · [源码锚点](SOURCE_EVIDENCE_MATRIX.md) · [LLD 版本](LLD_VERSION_DIFF_MATRIX.md)

## 静态输入与身份

| 输入 | 最小要求和用途 |
|---|---|
| Orderfile 和 manifest | 原始字节 SHA256、目标 DSO、架构和源码、训练二进制 build ID/SHA、profile SHA/格式、run/phase 定义、生成器版本。保留原始行、序号、名称、可选 TU、训练代码范围和权重。 |
| 最终 linker argv | 展开 response files，记录 clang/ld 路径、revision、payload SHA、target triple、ThinLTO/PGO/MLGO、GC/ICF、图模式/BP、脚本及其哈希。保留 missing/duplicate 告警，解析最后一个 Orderfile。 |
| 最终 ELF 和配对 debuginfo | 以 GNU build ID 和可用的 debuglink CRC 绑定，记录 class、e_machine、endianness、符号及代码范围。存在 post-BOLT 时记录布局阶段。 |
| Input section 证据 | link map、已加载的 ET_REL 或 LTO 后端对象/节索引、解析/保留/折叠记录和 script。只有宏展开或 nm 时可以输出观测值，实际 ISD、代表节和生效顺序为 UNKNOWN。 |
| 可选原因证据 | GC/ICF 诊断、why-extract、保存的 IR/DWARF/remarks、输入图、thunk relocation 与 `.ARM.exidx`。 |

节身份至少包括 `link_id`、OutputSection identity、ISD ordinal、archive/member/ThinLTO 临时对象 identity、input section index、ICF canonical id。对象名、节名、符号名或 VA 可能重复。记录 VA、file offset、实际大小及布局阶段；ARM 单列 Thumb 位，以规范化代码地址比较。源码见 `lld/ELF/Writer.cpp:1135–1262`、`lld/ELF/ICF.cpp:539–569`、`lld/ELF/Arch/ARM.cpp:465–487`。

## 匹配分类

逐条输出原始名、训练 source identity、phase/weight、候选集合、最终符号/节、canonical section、ISD、rank、最终范围、证据路径/版本/行号。匹配、存活、排版三个维度独立，标签可并存。

| 维度 | 状态 | 要求 |
|---|---|---|
| 名称和源身份 | `EXACT_UNIQUE`、`EXACT_AMBIGUOUS`、`NORMALIZED_UNIQUE`、`NORMALIZED_AMBIGUOUS`、`UNMATCHED`、`UNKNOWN` | 模拟对应 LLD 的精确字符串及 local/global 遍历。多 TU 同名可被 LLD 同时赋 rank，Validator 仍保留全部候选与歧义。归一化限有 TU/模块或保存阶段的来源证据。只有生成的唯一名字出现在实际消费的名单中，才计为应用后的生效。后缀及 clone/fragment 名作为线索。 |
| 存活和来源 | `LIVE`、`ICF_ALIAS`、`INLINED`、`ELIMINATED`、`NOT_EXTRACTED`、`COMDAT_DISCARDED`、`GC_DISCARDED`、`SCRIPT_DISCARDED`、`UNDEFINED`、`SHARED_IMPORT`、`ABSOLUTE`、`SYNTHETIC`、`UNKNOWN` | 用阶段性证据归因。ICF 需要代表节或折叠诊断；只有共同地址时记录地址别名候选。 |
| 布局 | `ORDERABLE_CODE`、`PRESENT_NOT_ORDERABLE`、`UNKNOWN`，附 `MATCHED_DATA`、`SHARED_INPUT_SECTION`、`FRAGMENT`、`GENERATED_HELPER` 等 | 要求 live executable canonical section 实际位于可排序的 ISD。函数入口、cold 片段、helper 和 linker thunk 分开。绝对、未定义、非代码及 `.init/.fini` 与 raw hit 分开。 |

按 LLD 规则 trim 和去重、保留首条顺序。保存原始行数、整行注释/空行、重复次数和 missing 警告。保留“链接器见到精确名字”和“目标函数身份唯一”两个字段。若多条名字命中同一节，期望 rank 取其最早条目。若不同节获相同 rank，记录 tie。源码见 `lld/Common/Args.cpp:75–86`、`lld/ELF/Driver.cpp:1292–1301`、`lld/ELF/Writer.cpp:1130–1192`、`lld/ELF/Symbols.cpp:292–324`。[源码矩阵](SOURCE_EVIDENCE_MATRIX.md)

## 指标与门禁

- **条目。** `N` 为去重后的原始可解析条目。 `M` 为至少一个确证精确命中的条目；`O` 为有唯一、可信源身份且证实已映射到可排序代码的条目；`U` 为无法判定目标身份或生效状态的条目。报告 `M/N`、`O/N`、`U/N`、计数和已证实不可适用的原因。歧义精确名可计入 raw hit，O 只计可信唯一名。若生成映射名单，报告原名单和实际消费名单各自的统计及映射。N=0 或身份冲突阻断。
- **唯一节与字节。** 统计已映射的唯一 canonical code section / 已知可排序 live code section。phase 0 的字节分母为冻结的训练参考代码范围并集，分子为可信已排序映射的参考范围并集。另报最终 live section 字节覆盖，使用独立的最终产物分母。共享节和 ICF 字节仅计一次。范围、大小或分母缺失时输出已知数量及 UNKNOWN。
- **ISD 内顺序。** 每个 ISD 中，按 canonical section 最小显式 rank 进行成对比较，`inversions / comparable_pairs` 可用 O(n log n) 计算。共同地址、同 rank、跨 ISD、跨输出节、缺地址、特殊后处理单列。无可比对项记 N/A。按 ISD 报告实际有序区域、未排序前后缀、间隙及 rank 来源。CDSort/BP 的残余排名需要有证据的算法输出或等效的归因记录。
- **图和布局。** 分层统计 emitted records/weights、可解析端点、canonical section pair 聚合、zero/self/cross-output、cross-ISD、获得 rank 的活节及可见落位。记录生效的排序分支、thunk 数量/大小/源 relocation、padding、`.text`、静态页分布、RELR、ARM unwind。静态页指标说明页大小、文件偏移和段映射口径。真实收益由后续实验核验。
此项证据留在受控档案。

此项证据留在受控档案。

## 最小测试矩阵

以下是以后执行的验收用例。本轮读取已有产物和静态上游预期。N 表示 native，T 表示 ThinLTO。图和排序器的语义用例固定平台 `de305f2`。

| ID | 场景 | 最小断言 | 现有证据或源码 |
|---|---|---|---|
| V01 | N 独立节、重复、空、整行和内联注释、缺失 | 首个重复项生效并有诊断；整行注释忽略；尾部内联注释参与精确字符串；缺失可见；空名单触发 Validator 门禁。 | `lld/test/ELF/symbol-ordering-file.s`；`Args.cpp:75–86`；已有 Native 小样 |
| V02 | N/T 两个 TU 的同名 local；T 裸名及 promotion 名 | 裸名可多命中并造成 tie；保留 TU 候选；带后缀精确名可赋 rank；无身份映射不自动去尾。 | 既有 promotion A/B；`FunctionImportUtils.cpp:143–159,309–323`；`Writer.cpp:1130–1192` |
| V03 | T internalized live、完全 inline；N 同一个节多函数 | live local 仍可匹配；inline 需正向证据；共享节只计一个布局单位。 | `FunctionImport.cpp:1795–1842`；`Writer.cpp:1135–1160` |
| V04 | N/T GC/COMDAT/未抽取/shared/absolute | Orderfile 无法使 GC 或归档提取保留该目标。分别报告不适用和 missing；缺原因证据记 UNKNOWN。 | `lld/test/ELF/symbol-ordering-file-warnings.s`；`Driver.cpp:3445–3518`；`Symbols.cpp:292–324` |
| V05 | N ICF off 对照 ICF all，多个 alias rank 冲突 | 有折叠证据时共享一个 canonical 节和范围，最早 rank 生效；仅同地址时不确定 ICF。 | `lld/test/ELF/symbol-ordering-file-icf.s:1–20`；`ICF.cpp:539–569` |
| V06 | N ARM/AArch64 outliner；AArch64 ELF MFS 开关 | 父入口、helper、cold 各算独立证据。节名前缀不能独立判定 splitting。ARMv7l 显式 Clang MFS flag 走拒绝路径。 | `MachineOutliner.cpp:905–929,1104–1122`；`Clang.cpp:6237–6247`；`TargetLoweringObjectFileImpl.cpp:1091–1132` |
| V07 | N/T 的有效/无效/无对象 CGProfile | 验证 2:1 重定位、正权重及符号索引；拆开原始记录、解析图和可落位边；格式错误不能当成空图。 | WP1.1 FFmpeg 样本；`lld/test/ELF/cgprofile-obj.s`、`cgprofile-rela.test`；`Driver.cpp:1045–1123` |
| V08 | N 重复、zero/self/cross-output/cross-ISD，含 GC/ICF | 合并 canonical 有向对；zero、自边及跨 output 不进 CDSort callCounts；跨 ISD 可能进图但不可跨域搬移。 | `CallGraphSort.cpp:299–327`；`ICF.cpp:539–569`；`Writer.cpp:1173–1262` |
| V09 | N 对象图 CDSort 默认、none、Orderfile 加图 | 显式覆盖名单，图处理残余；无图则无 CG rank；仅 HFSort 将图顺序写入 print-symbol-order。 | `lld/test/ELF/symbol-ordering-file-cgprofile-conflicts.s:1–38`；`CallGraphSort.cpp:247–347` |
| V10 | N BP 与对象图、BP 加 Orderfile、BP 缺 profile、文本图冲突 | BP 分支包括空结果均优先；显式列表覆盖 BP rank；非法选项组合有诊断。 | `Driver.cpp:1200–1244,1922–1928`；`Writer.cpp:1104–1168` |
| V11 | N script 两 ISD、.init/.fini、-r | 只比较同一可排序 ISD；特殊节和 -r 属不可比较；跨域 rank 不能改变成员归属。 | `lld/test/ELF/linkerscript/symbol-ordering-file.s`；`Writer.cpp:1247–1269,1298–1308` |
| V12 | N ARMv7l 小于、等于/高于 spacing，非执行对照，实际跨 range/state 跳转 | 检查中点边界和合法非首地址；区分 interworking/range thunk，记录最终地址与 exidx。 | `lld/test/ELF/arm-symbol-ordering-file.s:5–29`；`Arch/ARM.cpp:386–491`；`Writer.cpp:1222–1245,1518–1551` |
| 受控证据摘要 | — | — | — |
