# LLD 版本与能力核查

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

LLVM 22.1.8 的 tag、关键源码、帮助和固定夹具分别提供源码、CLI 支持和实际生效三层证据。核查 bundled linker 时，从带构建身份的 ELF 或原始工具取得版本、revision 与 payload hash，再检查对应源码和展开 argv。通用 Chromium roll 声明不足以确定产品 bundle 的实现身份。

| 证据 | 可下结论 |
|---|---|
| 固定 LLVM tag 与逐文件 SHA256 | 确认所列实现属于该源码版本 |
| ld.lld --version 与 --help | 证明已锁定工具的版本和声明选项 |
| 同输入、单开关、最终 ELF 与 Map | 证明固定 LLD 实验的布局是否变化 |
| 缺 bundle provenance 或完整 argv | 真实下游配置、运行行为与收益保持 UNKNOWN |

Bundled 产品证据留在受控档案。 [源码证据](SOURCE_EVIDENCE_MATRIX.md) · [原生 LLD 结果](../phase2/PHASE2_FINAL_REPORT.md)
