# Phase 2.2b LLVM Native Temporal PGO / BP PoC

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**验收建议 `PASS_WITH_OPEN_ISSUES`。** 合成 Temporal Profile 的 G0、A1/A2/E0/E1/F0 真实 ARMv7l 链接和全部冻结门禁通过。E1 保持显式名单并重排 CDSort 残余。F0 原生 BP 报告 3 个启动节、共 12 B。真实 ARM32 Temporal runtime 仍为 BLOCKED。Phase 2.3 尚未启动。[G0 与冻结预期](evidence/2.2b/G0.md) · [Temporal 验证](TEMPORAL_PROFILE_VALIDATION.md)

## 固定输入及实际布局

五组复用同一 Cortex-A9/Thumb-2 ET_REL 与同一个 indexed Temporal profdata。固定 22.1.8、ICF/GC、链接线程、CPU affinity、roots、emit-relocs、关闭 compression BP。真实原生输入图有一条 `.cg_profile res_from,res_to,4096` 和两条配对 `R_ARM_NONE`。各主组链接三次，组内 ELF、map 和诊断 SHA256 相同。每次保留完整 argv 及对象/profile 哈希。[输入锁](../../PUBLIC_ARCHIVE.md) · [对象重定位](../../PUBLIC_ARCHIVE.md)

| 组 | 原生比较 | 最终 ELF 布局 |
|---|---|---|
| A1 | 无排序基线 | `boot_a` 在前，`res_from/res_to` 被 68 KiB gap 分隔。 |
| A2 | A1 单独启用 CDSort | `res_from,res_to` 排在最前并相邻，启动函数继续分散。 |
| E0 | `llvm-profdata order` 原样输出，graph none | 显式命中按 `boot_b,pair_tail,boot_a` 的相对次序放置。`pair_head` 随共享节出现在 `pair_tail` 前。残余对仍分隔。 |
| E1 | 固定 E0 名单，启用 residual CDSort | 保持 E0 显式相对顺序，残余对移到前缀之后并相邻。 |
| F0 | 同 profile 启动 BP，graph none，无显式名单 | `boot_b,boot_a,boot_leaf.llvm.42` 位于前缀，共享的 `pair_head/pair_tail` 留在 gap 后。 |

原生 `order` 输出 5 个名字，E0/E1 有 **3 个精确可排序命中**，3 对同 ISD 比较均无反序。实际缺失告警是 `boot_leaf` 和 `profile_absent`。`boot_leaf.llvm.42` 的后缀为夹具显式写入，固定 LLD 的 BP 根名查找可接上该例。E0/E1 可由局部 `pair_tail` 选中整个 8 B 共享节。BP 对该节先登记全局 `pair_head`，仅有 `pair_tail` 的 trace 不形成同样的匹配。E0/E1 三个显式命中覆盖 16 B 输入节，F0 原生汇总为 12 B。两个数字各有口径。[E1 Validator](../../PUBLIC_ARCHIVE.md) · [F0 原始日志](../../PUBLIC_ARCHIVE.md) · [实际顺序](evidence/2.2b/audit/layouts.json)

Offline BP 以 trace 位置构造名称节点和前缀窗口，Native BP 用 live InputSection 代表和 section 字节构窗。A2−A1 隔离纯 CDSort，E1−E0 隔离残余 CDSort。F0−A1 验证原生 startup BP。E0/F0 同时存在符号匹配、节粒度和构窗差异，不能单独归于分区算法。没有导出或重放内部逐节 rank。F0 verbose 的 16 KiB 顺接页代理面积为 5，单独保留。默认 ISD 用实际 argv、单一 ET_REL、无脚本及 map 的推导收据；冻结 Validator 未修改。[Offline 源码](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/ProfileData/InstrProf.cpp#L1071) · [Native 代表源码](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/BPSectionOrderer.cpp#L74) · [拓扑收据](../../PUBLIC_ARCHIVE.md)

## 量化结果

所有主组的 `.text` 为 69,664 B，ELF 为 70,848 B，padding 为 0 B，thunk 为 0 / 0 B。实证 Thumb `R_ARM_THM_JUMP24` 在全部主组直接落到目标，A2/E1 的残余对位移为 0。整段 executable PT_LOAD 为 **18 / 2** 个 4K/64K 页，固定四个启动符号范围为 **2 / 2** 页，组间相同。VA 与文件页计数在该夹具上一致。[完整 BP 对照 TSV](evidence/2.2b/audit/BP_COMPARISON.tsv) · [分支证据](evidence/2.2b/audit/branches.json) · [零增长门禁](evidence/2.2b/audit/SIZE_GATES.tsv)

| 组 | 固定 Offline 精确三名页数 4K / 64K | 固定 residual pair 页数 4K / 64K | Link wall 中位 ms（3 次） | Peak RSS 最大 KiB |
|---|---:|---:|---:|---:|
| A1 | 2 / 2 | 2 / 2 | 7.613 | 47,252 |
| A2 | 2 / 2 | 1 / 1 | 7.716 | 47,444 |
| E0 | 1 / 1 | 2 / 2 | 7.843 | 47,188 |
| E1 | 1 / 1 | 1 / 1 | 7.993 | 47,576 |
| F0 | 2 / 2 | 2 / 2 | 7.652 | 48,020 |

固定四名启动范围的第四项为 `boot_leaf.llvm.42`。各组使用相同符号集合、实际 PT_LOAD 与半开范围计算页面。Link wall 包含 wrapper 进程，峰值来自 GNU time，三次仅作资源量级比较。没有运行时缺页或启动数据。

## 测试闭合与 Phase 2.3 准入

V09 的实际残余和 V10 的实际 BP 已验证。缺 profile、与显式文本 call graph 冲突的调用均被拒绝。零 trace 的 F0 报 0 节，最终 ELF SHA256 等于 A1。合成容量、截断、输入逆序和重复哈希检查通过。运行目录小于 24 MiB，实际 1 次汇编、18 次链接调用（含 2 个预期拒绝）、41 次 profile 工具调用。没有执行新 ARM ELF、板测、全量 WebEngine 构建、LLVM 修改或 BP Replay。[测试 Markdown](evidence/2.2b/audit/TEST_RESULTS.md) · [JSON](evidence/2.2b/audit/TEST_RESULTS.json) · [TSV](evidence/2.2b/audit/TEST_RESULTS.tsv) · [完整证据哈希](evidence/2.2b/artifacts.sha256)

**Phase 2.3 建议 `CONDITIONAL GO`。** 单独批准后可汇总 2.2a/2.2b L0 实证、静态布局质量、可复现性和产品 blocker。产品仍需匹配的 build/graph/trace 和 phase 证据。ARM32 runtime 须先补齐查验 sysroot 缺少的 target profile archive 并取得独立运行授权。Phase 2.3 及产品验收均未启动。[Phase 2 计划](../phase1/PHASE2_EXECUTION_PLAN.md) · [开放问题](../phase1/OPEN_ISSUES.md)
