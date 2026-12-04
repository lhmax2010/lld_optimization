# LLVM LLD ARM EHABI / ICF 语义一致性修复：源码候选

日期：2026-12-04。**状态：Patch 已形成；静态预修复证据已复核；修复版 LLD 编译及 lit 结果 NOT_RUN；产品准入仍 BLOCKED。** 本轮未连接设备、运行已有异常失败复现程序、构建业务/镜像、启动 QuickBuild 或提交 Gerrit。

## 1. 已有工作及源码身份

直接复用[前轮审计](../safe_icf_ehabi_image_audit/REPORT.md)的 LWE 994 组结果、异常组分类和已保存的合成输入；本轮没有重跑其 ARM 异常失败程序。开工时原审计目录有已发布的合成 ELF、日志与建议 lit，但没有本次的 LLD 源码修改或修复版 LLD 构建结果。本轮独立源码工作树位于 `source/`，基于 Tizen Safe ICF 提交 `96bcbbe63379f1cb45e1c08f3ff7aa98abcb6a90`；原仓库与既有报告未修改。

本地已保存的 Tizen LLVM 仓库同时包含 Parent `2c661e1c3976c8108987e05049af5cafd665a18d` 和 Safe ICF downstream。两提交的 `lld/ELF/ICF.cpp` **SHA-256 均为 `f46336c74930c179a0631eb38e82ea9512d7419f7fee3c45320bff95faf66a70`**。Safe ICF 相对 Parent 在 `lld/ELF` 仅修改 `Driver.cpp` 11 行，新增默认启用条件；没有改 ICF 或 EHABI 处理。故本补丁作为独立正确性修复，不改变现有默认策略，亦可针对相同的 Parent ICF.cpp 审核。

该 `ICF.cpp` 中 `isEligible` 跳过 `SHF_LINK_ORDER` 的 `.ARM.exidx` 本身；`equalsConstant` 只比较代码节内容和其直接重定位；`run` 对 `.eh_frame` LSDA 所关联代码赋唯一类号，却未把 ARM EHABI 描述纳入代码等价类。折叠时被丢弃代码节的 `dependentSections` 被标死。`InputFiles.cpp` 把 `SHF_LINK_ORDER` exidx 挂在代码的 `dependentSections` 上，`SyntheticSections.cpp` 随存活代码重建 exidx，缺少条目时合成 CANTUNWIND；这解释了为何两个机器码相同、EHABI 不同的函数可能失去原展开记录。源码和既有异常实验共同支持该缺口；不是仅由 `.text` 缩小推断。

对上游进行了有界核查：[LLVM 22.1.8 ICF.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/ICF.cpp) 与当前[上游 ICF.cpp](https://github.com/llvm/llvm-project/blob/main/lld/ELF/ICF.cpp) 的可见路径仍只将 `.eh_frame` LSDA 单独保护，未看到 ARM `.ARM.exidx` 等价判定；已有 [arm-icf-exidx.s](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/test/ELF/arm-icf-exidx.s) 测试相同 unwind 的折叠，未覆盖不同 unwind 的安全性。[上游 exidx 去重讨论](https://reviews.llvm.org/D40967)明确只把同为 CANTUNWIND 或相同内联描述作为简单等价，不尝试将 `.ARM.extab` 引用判等。**在本轮有界检索中未找到可直接移植的对应正确性修复**；这不是“上游不存在任何修复”的全量证明。[Arm EHABI 规范](https://github.com/ARM-software/abi-aa/blob/main/ehabi32/ehabi32.rst)说明 CANTUNWIND 对异常传播的影响以及指向 personality 的 `R_ARM_NONE` 依赖。

## 2. 最小保守 Patch

[补丁文件](arm-ehabi-icf-correctness.patch)只改 `lld/ELF/ICF.cpp` 并添加两个 `lld/test/ELF` 测试，**不修改 Driver 默认 ICF 策略、Clang 或 C++ ABI**。主逻辑：

| ARM 可执行输入节的 EHABI | 候选处理 |
|---|---|
| 无关联 exidx，链接器将合成 CANTUNWIND；或单条显式 CANTUNWIND | 仅与同等描述比较，可继续折叠 |
| 单条相同内联 unwind 字，且 exidx 的 `R_ARM_PREL31` 指向本代码节 | 比较 unwind 字与 `R_ARM_NONE` personality 依赖的同一符号身份；相同才折叠 |
| 不同内联描述、CANTUNWIND 对可展开描述 | 分开等价类 |
| `.ARM.extab` 引用、多个 exidx 条目、缺失或异常关联重定位、非 ARM32 REL 输入 | 保守唯一化，暂不折叠 |
| 非 ARM ELF | 原行为不变 |

这种“先证明简单等价，否则不折叠”的边界避免对 `.ARM.extab` 的 personality、handler、LSDA 及其重定位做不完整的字节比较。它保留 CANTUNWIND 与简单相同 inline 的合法折叠，但**相同 extab 也暂不折叠**，可在后续经过语义规范化后再扩展。实际 LLD 编译尚未执行，因此这是**待编译/待审核的源码候选**，不是已验证修复。

## 3. lit/FileCheck 回归设计与已执行的静态检查

[ARM lit 源](lit/arm-icf-ehabi-descriptors.s)覆盖：相同代码及 CANTUNWIND 应继续折叠；相同代码及相同 inline unwind 应继续折叠；相同代码但 CANTUNWIND、普通 inline、不同 inline 不可混折；两组具有 `.ARM.extab`、personality 及不同 handler 数据的函数不可混折。分别指定 `--icf=safe`、`--icf=all`，由 FileCheck 核对折叠日志及 `llvm-readelf --unwind` 的函数记录。[非 ARM lit 源](lit/icf-ehabi-non-arm.s)验证 x86-64 的同码函数仍可按 Safe ICF 折叠。现有 ARM 测试 `arm-icf-exidx.s` 仍应保留并通过。完整补丁的测试路径可直接放入 LLVM 标准 `lld/test/ELF/`。

本轮只**汇编、静态链接、读取 ELF**，没有执行任何 ARM 目标程序。使用已保存的 native LLVM 22.1.8 `llvm-mc`/`ld.lld`/`llvm-readelf`，[实际命令](STATIC_COMMANDS.md)、原始 stdout、ELF 和哈希在 `test-output/` 与 [STATIC_RESULTS.json](STATIC_RESULTS.json)：

| 静态检查 | 结果 | 含义 |
|---|---|---|
| ARM/x86 测试源由 `llvm-mc` 汇编 | PASS | 输入语法与目标格式有效 |
| 未修复 ARM LLD `--icf=safe` 链接 | PASS（链接动作） | 错误折叠 `inline_a`、`inline_b`、`different`、`extab_b`；目标 lit 预期失败 |
| `--icf=none` 的 ARM `--unwind` | 7 个具名测试函数均存在 | 静态对照 |
| 未修复 `--icf=safe` 的 ARM `--unwind` | 只剩 `cant_a`、`extab_a` 具名记录 | 不同 EHABI 被并入 survivor；不等于运行时结果 |
| x86-64 未修复 Safe ICF | PASS | `.text.second` 折入 `.text.first`，作为非 ARM 边界对照 |
| 补丁版 LLD 构建、标准 lit/FileCheck | **NOT_RUN** | 当前独立工作树无已配置的 LLD build 目录，环境中未发现 FileCheck；不启动新全量 LLVM 构建 |

静态原始记录包括 `arm-link.stdout`、`arm-relocations.txt`、`none-unwind.txt`、`safe-unwind.txt`、`x86-link.stdout`。ARM object 的 inline 条目使用指向标准 personality 的 `R_ARM_NONE` 和指向自身代码的 `R_ARM_PREL31`；extab 条目另有指向 `.ARM.extab` 的 `R_ARM_PREL31`，恰为补丁的接受/保守拒绝边界。`git diff --cached --check` 已通过；**没有修复版编译结果，不宣称 lit PASS 或 C++ 异常行为已修复**。

## 4. 影响、限制与后续门禁

补丁增加约 75 行 ICF.cpp 代码与两份 lit 测试；链接时对 ARM 可执行输入节读取关联 exidx，ICF 常量比较阶段额外比较简短签名。实际链接时间/峰值内存未测。最主要收益代价是带 extab 或复杂 exidx 的函数组暂不折叠。前轮 LWE 符号审计有 994 组，其中 35 组混合 EHABI、184 组含 generic-personality/extab 成员；前轮给出的约 292,874 B 是“跳过任何可展开成员折叠”的**粗略函数体代理**，不是本 Patch 的实测损失。只有修复版包级受控重链才能量化 ELF/RPM 净收益和实际折叠变化。

剩余问题：

1. 在**隔离且已配置的** LLVM 22.1.8 构建目录编译本 Patch，跑新增与既有 ARM ICF/exidx lit、非 ARM 回归；校验编译器与最终 `ld.lld` 身份。当前这一步 **BLOCKED/NOT_RUN**，故补丁还不能合并或推广。
2. 由 LLD owner 审核 `R_ARM_NONE` personality 符号身份、无显式 exidx 的合成 CANTUNWIND 边界、ARM big-endian、REL/RELA/CREL 和多条 exidx 的保守行为；必要时补充最小静态测试。当前 Patch 对复杂格式选择唯一化，不伪称完整语义比较。
3. 修复版通过 lit 后，再对已审计 LWE 与少量高收益包作受控单包链接，比较 EHABI、折叠组、ELF/RPM 及链接开销；业务异常展开与设备测试另行安排。当前限制下不得运行已有异常失败复现程序。

**决策：保留 Patch 供代码审查，但 Safe ICF 产品化继续 BLOCKED。**只有修复版 LLD 构建、静态回归及组件级异常功能门禁均通过，才可讨论恢复默认启用策略。本轮没有修改 Safe ICF 下游提交或提交 Gerrit。
