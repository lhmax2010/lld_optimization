# FFmpeg Temporal Profile 与 AutoFDO Release 函数身份

**原始 trace 低于 E0/E1/F0 的准入门槛。** 两个构建使用相同 FFmpeg revision 和 ARMv7l ABI。训练 DSO 仅含 H.264 PoC 所需配置。AutoFDO Release 的 `-funique-internal-linkage-names` 使一部分静态 C 函数使用 mangled 名及 `.__uniq.` 后缀。 [配置证据](evidence/3.2b1/config-comparison.txt) · [报告](PHASE3_2B1_REPORT.md)

## 匹配、歧义和字节覆盖

| 指标 | 完整两条 trace 的身份并集 | 首帧前的身份并集 |
| --- | ---: | ---: |
| 非 marker profile 身份 | 203 | 162 |
| Release ELF 唯一精确名 | 123（60.59%） | 110（67.90%） |
| 锁定 Release 对象有精确符号定义 | 123 | 110 |
| Root 命中 / 仅 Root 新增 | 123 / 0 | 110 / 0 |
| 精确名歧义 / Root 歧义 | 0 / 0 | 0 / 0 |
| 无精确名或 Root 候选 | 80 | 52 |
| 有同 TU、ELF、Map、ET_REL 证据的精确关联 | 120 | 108 |
| 已知训练 ELF 函数字节并集 | 284,088 B | 277,896 B |
| 上述同 TU 关联覆盖的训练字节 | 224,820 B（79.14%） | 221,608 B（79.74%） |
| 上述同 TU 关联覆盖的 Release 字节 | 120,632 B（Release .text 的 3.58%） | 118,520 B（3.51%） |
| 训练 ELF 中无法绑定唯一大小的 profile 身份 | 42 | 22 |

Release `.text` 分母为 3,372,792 B。训练字节分母只计已知的函数范围，大小未知的条目保留 UNKNOWN。字节覆盖用半开区间并集去重，描述交叉构建归属和既有代码位置。运行热度、页故障与布局差异需要单独验证。 [完整映射](evidence/3.2b1/identity/canonical-identity.tsv) · [首帧映射](evidence/3.2b1/identity/startup-identity.tsv) · [计数与范围](evidence/3.2b1/identity/)

## 证据口径

1. **直接证据。** Validator v0 读取固定 R-A1 ELF、Map 和原 order 名单的纯链接名视图。包含 marker 的 207 条中有 123 条唯一精确命中，其余 84 条不在最终符号表，含 4 个训练专用 marker。复验了 363 个 Release ET_REL 的 Phase 3.1 SHA256，并独立统计可执行函数定义。此名单没有参与链接，顺序生效和 ISD 状态为 UNKNOWN。 [Validator 摘要](evidence/3.2b1/identity/canonical-validator-summary.json) · [R-A1 实验](PHASE3_1_REPORT.md)
2. **Root 模型。** LLVM 22.1.8 解析 IRPGO 文件和 linkage name，再处理末尾 `.Tgm`、`.llvm.` 或 `.__uniq.`。离线按该行为在 ELF 函数范围与对象定义分别统计，保留多候选。Root 不去除 Itanium `_ZL` 名字前缀及其编码参数。实际 Native BP 只从有效输入节选代表符号，此处的名字查找只给出候选集。 [Root 实现](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/Common/Utils.cpp#L17-L22) · [Profile 解析与匹配](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/include/lld/Common/BPSectionOrdererBase.inc#L178-L205) · [节代表条件](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/BPSectionOrderer.cpp#L65-L100)
3. **同 TU 精确关联。** 训练 ELF 的函数名、正大小和 DWARF 源路径必须唯一。Release 还要绑定 Validator 的唯一 Map 行，并验证锁定 ET_REL 的同名符号及该 input section。三条全量精确命中没满足同 TU 证据，保留名称命中，跨构建归属为 UNKNOWN。
4. **额外的 DWARF 同源证据。** 对原来未命中的局部名，在两个 ET_REL 中核对 DWARF 函数名、源文件和声明行，绑定 Release 的实际 `DW_AT_linkage_name`，再确认该定义存在于锁定对象、Map 输入节和最终 ELF。完整 trace 的 **37/80** 条、首帧前 **29/52** 条取得同源证据，对应的 Release 区间并集分别为 **27,072 B、25,956 B**。未见多候选声明，其余 43 条与 23 条保留 UNKNOWN。该分析未产生重写名单，原始精确及 Root 指标维持上述口径。 [全量 DWARF 证据](evidence/3.2b1/identity/canonical-dwarf-source-joins.tsv) · [首帧 DWARF 证据](evidence/3.2b1/identity/startup-dwarf-source-joins.tsv)

例如，训练 profile 的 `src/libavcodec/h264dec.c;h264_decode_frame` 与 Release 的 `_ZL17h264_decode_frameP14AVCodecContextP7AVFramePiP8AVPacket.__uniq.54001675392341311252363326911312447615` 关联至同一声明 `libavcodec/h264dec.c:1019`，Release 现有 ELF 定义大小为 2,660 B。剥离 `.__uniq.` 后仍保留 `_ZL` 及参数编码。未匹配条目的消除原因没有从名字推断。 [逐项证据](evidence/3.2b1/identity/canonical-dwarf-source-joins.tsv)

## 进入 E0/E1/F0 前的最小补证

先把训练构建的组件配置及内部 linkage name 策略和 Release 对齐，再核对实际生成的 IRPGO 标识。E0/E1 需要以冻结 Release 对象的精确符号验证最终输入，F0 需要独立验证原生 Root 和输入节代表资格。即使把已审计的 DWARF 联结作为候选，当前可解释的身份也只到全量 160/203（78.82%）、首帧前 139/162（85.80%），低于登记的 90%。通过名称和字节门禁后，再独立申请布局对照。
