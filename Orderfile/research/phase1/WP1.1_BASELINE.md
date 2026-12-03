# WP1.1 Source & Configuration Baseline Investigation

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**验收结论：静态调查完成，可提交验收。** LLVM 22.1.8 官方源码、两个 Tizen Base 固定源码、已发布 WebEngine 配置和现有优化产物已建立可追溯基线。目标 WebEngine 的完整链接参数及优化归因仍为 UNKNOWN。依据设计 v1.2 §10.0–10.1，仅执行了静态读取、哈希和现有 ELF 检查。[设计 v1.2](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L448) · [源码矩阵](SOURCE_EVIDENCE_MATRIX.md) · [配置矩阵](TIZEN_LAYOUT_CONFIG_MATRIX.md) · [未决问题](OPEN_ISSUES.md)

## 已核实的基线

1. **LLVM 22.1.8 的本地源码身份已闭合到官方发布。** 本地 tarball SHA256 匹配官方 release asset，固定 tag 解析到 `ca7933e47d3a3451d81e72ac174dcb5aa28b59d1`。设计要求的 16 个文件和另选的 26 个文件均通过本地目录、tarball 成员和官方 commit 三方对照。两个 Tizen Base revision 各有 39/42 个文件逐字节匹配上游，3 个差异均为 Clang Driver 相关文件，已归档差异。历史 SRPM 的两份补丁已归档，新近发布 SRPM 的实际 Source0 和生成补丁清单仍为 UNKNOWN。[官方发布](https://github.com/llvm/llvm-project/releases/tag/llvmorg-22.1.8) · [逐文件比较](../../PUBLIC_ARCHIVE.md) · [Tizen 比较](../../PUBLIC_ARCHIVE.md) · [补丁清单](../../PUBLIC_ARCHIVE.md)
此项证据留在受控档案。
4. **FFmpeg ARMv7l AutoFDO 已生成有效 CGProfile 链接输入。** M1 既有先导实验 的 Sample PGO 锁及消费 JSON 绑定现有构建。每套从 libavcodec 和 libavutil 各选 4 个同名对象。AFDO 8/8 有图，共 89 条正权重记录；BASE、BASE-r 各 0/8。89 条记录都具有两条位于同一记录偏移的 `R_ARM_NONE`，并指向有效符号表索引。12 条边的两端都指向同一输入对象中不同的可执行节；77 条涉及该对象中未定义的端点，链接后的解析和存活状态 UNKNOWN。对象中的 hot/cold 类函数节总数为 AFDO 47、两套对照各 5；配对 DSO 的 `.text` 也不同。最终 CDSort 参与情况和 WebEngine CGProfile 仍待判定。[对象记录及 SHA256](../../PUBLIC_ARCHIVE.md) · [边的权重与符号](../../PUBLIC_ARCHIVE.md) · [profile 哈希](../../PUBLIC_ARCHIVE.md) · [现有 DSO 检查](../../PUBLIC_ARCHIVE.md)
此项证据留在受控档案。

## 证据索引及核验口径

| 证据 | 归档 | 核验口径 |
|---|---|---|
| 上游 tarball、tag 和关键源码 | [上游验证](../../evidence/source-provenance/upstream-verification.log) · [SHA256](../../evidence/source-provenance/tarball.sha256) · [对照](../../PUBLIC_ARCHIVE.md) | 流式读取已有 tarball 的指定成员，使用固定 commit 的对应官方字节。 |
| Tizen SRPM 与 Git revision | [历史 SRPM](../../PUBLIC_ARCHIVE.md) · [平台关键文件哈希](../../PUBLIC_ARCHIVE.md) · [de305f2 取证](../../PUBLIC_ARCHIVE.md) · [61ef5d3 取证](../../PUBLIC_ARCHIVE.md) | 历史 SRPM 基于原提取回执。两个现行对照 revision 经 Gerrit 按完整 commit 只读取得，另用发布 RPM VCS 记录绑定快照。 |
| 受控证据摘要 | — | — |

## WP1.2 准入建议

此项证据留在受控档案。
