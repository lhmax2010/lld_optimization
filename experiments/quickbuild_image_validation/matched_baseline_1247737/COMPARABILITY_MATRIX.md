# 1247737 与两张 Candidate 的可比性矩阵

| 层级 | Safe ICF 1246356 | Guarded RELR 1245047 | 归因边界 |
|---|---:|---:|---|
| Unified 项目修订差异（1,028 项） | 0 | 0 | 源码快照匹配 |
| Base 项目修订差异（251 项） | 仅 LLVM | 仅 LLVM | 预期实验变量 |
| 镜像配方（去掉 snapshot/date） | 相同 | 相同 | 架构/分区/包选择配方匹配 |
| 安装包 NEVR 和源码身份（1,250 项） | 0 差异 | 0 差异 | 没有 dali3-adaptor 或 glibc 版本漂移 |
| 同路径、同包/源码/版本 ELF（2,838 条） | 2,838 | 2,838 | 全部可做静态配对 |
| 字节完全相同 ELF | 1,983 | 1,496 | 严格无变化对照 |
| 哈希变化 ELF | 855 | 1,342 | 需按具体优化证据再分类 |
| 实际 `.text` 缩小 ELF | 561 | 0 | ICF 的主要代码体积观察 cohort |
| 新增 RELR ELF | 0 | 1,329 | RELR 直接生效 cohort；字节差 −6,783,840 B |
| 未新增 RELR 但哈希改变的 ELF | 855 | 13 | RELR 的 13 个净文件大小差为 0；见 `derived-summary.json` |
| 字节完全相同 RPM 归档 | 353 | 353 | 旧 RPM 复用/完全相同的直接证据 |
| 哈希变化 RPM 归档 | 897 | 897 | 不能仅由哈希推断发生源码重链；可能包含 RPM 元数据 |
| 发布 Profile URL | 不同 | 不同 | 源码 manifest 相同，但 Profile URL 的差异保留为环境不确定性 |
| Base RPM 归档哈希 | 746/1,704 不同 | 746/1,704 不同 | LLVM 及下游重建/元数据变化；非实验依赖非逐字节冻结 |
| Base NEVR 差异 | 5 个 x86_64/noarch | 0 | ICF 的 5 项不在 headed ARMv7l 安装清单中 |

**分级：**

1. **严格匹配**：同路径、同源码版本且 ELF 哈希相同的 1,983/1,496 对，可作为无变化对照；源码/recipe/NEVR 层面的完整 2,838 对是匹配输入 cohort。
2. **有直接优化证据的变化**：RELR 的 1,329 对带有效 RELR/ABI 标记、目标数守恒；ICF 的 LWE DSO 具有经匹配 debuginfo 证明的函数地址折叠，561 对 `.text` 缩小可作代码体积观察 cohort。具体字节归因仍受未完全冻结的二进制构建环境约束。
3. **剩余漂移/未知原因**：RELR 的 13 对无 RELR 而哈希变化、ICF 的 294 对 `.text` 未缩小但哈希变化、两张镜像各 897 个不同哈希 RPM 的具体重建原因。此类变化不得笼统归于 LLD 选项。

旧 P0 比较器的 `pair_status=SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS` 是沿用旧 Baseline 的保守标签；本次由 `input-comparability.json` 重新检验新 Parent 后，**不要把该枚举当作“源码不匹配”**，也不要据此声称所有 Base 依赖逐字节相同。

原始、逐项证据：[input-comparability.json](input-comparability.json)、[ICF ELF pairs](icf-elf-pairs.csv)、[RELR ELF pairs](relr-elf-pairs.csv)、[derived-summary.json](derived-summary.json)。
