# Generation v0.3 · M6 真实共享资产准入

**共享输入完整性通过，真实生成 BLOCKED，交付 0/15。** Generation 基线为 `88b9981575f0ac1a28301295c30bac574d59ed00`，共享资产为 `f58bb869a6024fca5d92a901462e51fe119f8e5c`。核对 Git 固定树与 SHA256SUMS 的文件集合，175 个文件逐一通过 SHA256 校验。ASSET_INDEX、FORMAT、Entry 索引和 provider 表、objects 与 Temporal manifest 均在覆盖范围内。双方历史构建身份按该索引所固定的 FFmpeg 8.0.1/Tizen 源码、LLVM 22.1.8 和 ARMv7l Thumb-2 核查。 [固定共享目录](https://github.com/lhmax2010/autofdo_bolt_agent/tree/f58bb869a6024fca5d92a901462e51fe119f8e5c/docs/shared/orderfile_joint) · [离线核验回执](ASSET_ADMISSION.json)

## 已确认的训练输入

- C_E 原始 Entry TSV 10 份、8,770 条；C_A 10 份、8,720 条。各保留 10 个独立进程引用及 7 个实际观测 provider。逐条比对 JSONL 的进程序列、provider、Build ID、ELF-relative return PC、Thumb callsite probe、可执行 PT_LOAD 文件偏移及 ELF 候选别名。每轮权重按实验设为 1，固定 M6 parser 校验完整性及零丢失，原始 footer 共 0 late callbacks。PID、TID 无记录。Decode 单线程参数不足以推导 Entry 线程归属。
- C_U 真实 Temporal 共有 70 份 profraw（10 轮 × 7 provider）。用固定 LLVM 22.1.8 读取全部 binary ID；对三个目标库分别核对 10 条 trace 的顺序、权重和记录，并逐库重放 merge，三个 indexed profile 均与共享 profdata 字节一致。本轮未运行 order。
- 共同训练场景由 M6 索引固定为 BBB 720p、目标冷态、解码 60 帧、`-threads 1`。C_U 使用 combined Entry + Temporal 插桩；同时存在 bare entry hook 和 IR Temporal 插桩。冻结 v0.1 使用独立的纯 Temporal 构建及 H.264 PoC，原 199 条名单与覆盖率不适用于本轮。
- 共享轴上的 A-DEF/C_A 指向同一 M1 AutoFDO extbinary SHA。逐文件复核了 A-DEF 三个封存的编译 Profile 副本；C_A 编译 Profile 关联来自固定资产索引和原构建锁，逐 TU 的原编译对象仍缺。

[原始格式与场景](https://github.com/lhmax2010/autofdo_bolt_agent/blob/f58bb869a6024fca5d92a901462e51fe119f8e5c/docs/shared/orderfile_joint/ASSET_INDEX.md) · [固定输入证明](ASSET_ADMISSION.json)

## 构建原件与共同 Release

实际核验 C_E、C_A、C_U、A-DEF 三库共 12 对部署 ELF 和 debug ELF 的 SHA256、GNU Build ID。额外核验 Entry 其余 provider 的 ELF 与 debug ELF。C_U 与 A-DEF 各有三份封存闭包。逐成员比对 response、库、归档及构建输入，三个目标的 ET_REL 各为 367、116、103 份。两组共 1,172 份对象。对象中的同名定义及 DWARF 源位置仅作候选证据。

历史保留收据显示 C_E、C_A 的原 GBS BUILD 树已清理；已知保留目录和原工作树路径均未找到可用 ET_REL 或原始 Map。C_U、A-DEF 的封存 response 无 Map 输出选项，在已知可读历史归档位置也未找到可对应的原始 Link Map。核验通过的 response/member closure 尚缺对象节到最终 ELF 地址的归属证据，严格身份门禁因此仍阻塞。未从归档外推断或生成 Map。 [构建核对](ASSET_ADMISSION.json) · [既定身份门禁](../SHARED_IDENTITY_SCHEMA.md)

## 逐库诊断

| 训练配置 | 库 | 样本身份数 | 唯一 ELF 同名范围 | Training-only | 其余未解释 | 同名候选覆盖的已知训练字节 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| C_E | avcodec | 255 | 246 | 9 | 0 | 97.4034% |
| C_E | avformat | 176 | 171 | 5 | 0 | 95.9057% |
| C_E | avutil | 184 | 183 | 1 | 0 | 99.6082% |
| C_A | avcodec | 265 | 265 | 0 | 0 | 100.0000% |
| C_A | avformat | 171 | 171 | 0 | 0 | 100.0000% |
| C_A | avutil | 185 | 185 | 0 | 0 | 100.0000% |
| C_U | avcodec | 257 | 242 | 10 | 5 | 97.9157% |
| C_U | avformat | 196 | 174 | 17 | 5 | 94.2139% |
| C_U | avutil | 195 | 185 | 5 | 5 | 98.4218% |

分母是各组各库已观测且大小已知的训练函数范围并集；分子是有唯一同名 Release ELF 候选的范围并集。同址重叠字节去重。该比例不衡量整个库，也不能作为严格匹配率。C_U 的 15 个未解释且大小未知的身份不进入字节分母。其中两个有 Release 同名符号但无训练独立范围，13 个两端无可用独立范围。当前观察的 Alias、歧义、经证实的 Release inline-only 和 `llvm.*` 诊断命中均为 0；实际内联／GC／ICF 排除原因仍为 UNKNOWN。历史 P1 的 `llvm.*` 异常属于另一配置，本轮未通过过滤掩盖任何记录。所有组严格准入身份数为零。

公开 Identity TSV 仅保留诊断身份哈希、数量和分类。完整原件关联、名字、源位置、候选对象与事件上下文只写入本地受控目录。 [逐身份诊断](IDENTITY_MAPPING.tsv) · [覆盖率及字节分母](COVERAGE.tsv)

## C_E／C_A 替代身份方案 · PENDING_INDEPENDENT_APPROVAL

1. 优先找原 GBS 任务快照或离线封存，核验生成任务身份、对象 SHA、原 Map、构建锁及 ELF/Debug Build ID。若 ET_REL 无法恢复，封存当前已匹配 ELF/Debug 与 provider 的各自 SHA 和 Build ID，使用 ELF 执行段和 Thumb 地址规则定位函数。
2. 对每个训练候选提取 DWARF CU 身份、`DW_TAG_subprogram` 范围、`DW_AT_linkage_name`、声明点、`DW_AT_specification` 和 `DW_AT_abstract_origin`。由原构建参数及源 revision 证明逻辑 TU，单独处理宏和内联实例。范围重叠、多别名、缺失或矛盾的 TU 保留 UNKNOWN，不能用同名或同址自动裁决。
3. Release 侧仍须原 A-DEF Map 或能独立核验为等价的原始输入节归属证据，逐条连到 A-DEF ET_REL 输入节、符号、地址和 CU。记录 ELF/DWARF-only 提议与完整 ET_REL/Map 证据的差异和误认。收齐正向控制的原 Map 后，先在可核验的 C_U/A-DEF 控制上复核重名、别名、内联和未匹配边界，再请独立评审批准方法与准入门禁。批准前维持原严格门禁。

## 交付与继续条件

J3/J5 共用同一 C_E 原始数据、run 边界、权重及诊断投影摘要；J4/J6 对 C_A 同样核对。正式可消费的公共投影和排除清单尚未获准。J7 的原生 Profile 输入已通过完整性检查，缺少 C_U、A-DEF Map 及完整身份／排除证明。五臂共同绑定同一 A-DEF 三库封存闭包。每个 arm × DSO 的阻断及未生成回执见交付清单。无真实名单、编译、重新采集、重链接或设备操作。 [Joint G0 草案](JOINT_G0_DRAFT.md) · [交付清单](ORDERFILE_DELIVERY_MANIFEST.tsv)

## 复现检查

两个独立输出目录的资产回执、公开及受控身份 TSV、覆盖率 TSV 均逐字节一致。独立汇总 1,884 条诊断身份，逐库复算类别、观测计数和已知字节比例，并检查 15 个交付位均为 BLOCKED。七项既有联合测试及 v0.1/v0.2 冻结证据检查均通过。联合测试使用合成夹具，真实准入结论来自上述 M6 原件。 [核验入口](../README.md#真实-m6-资产离线核验)
