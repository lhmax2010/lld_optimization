# LLVM 22.1.8 布局配置核查

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

有效构建配置以展开 argv、输入节与最终 ELF 确认。包参数、编译器默认值、下游显式覆盖和运行效果分别记录。

| 路径 | 核查点 |
|---|---|
| Function sections / ThinLTO | 后端 ET_REL 节粒度、名称、导入和提升 |
| GC / ICF | 最终 argv、原始诊断和代表输入节 |
| Orderfile / CDSort | 最后生效参数、有效对象图、最终节序及 ISD |
| Temporal PGO / BP | 原始和索引 profile、容量、长度、启动 BP 和压缩 BP |
| RELR | packed relocation 参数、动态标记和节 |
| Outliner / MFS / BOLT | 实际后端或后链接产物及最终 ELF 布局 |

具体产品构建身份和私有配置留在受控档案。 [源码证据](SOURCE_EVIDENCE_MATRIX.md) · [FFmpeg 的固定配置](../phase3/PHASE3_1_REPORT.md)
