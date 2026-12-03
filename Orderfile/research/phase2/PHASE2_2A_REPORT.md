# Phase 2.2a ARMv7l Orderfile / CDSort Native PoC

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**验收建议 `PASS_WITH_OPEN_ISSUES`。** 本地 ARMv7l Native L0 的四组对照、布局 oracle 和尺寸门禁均通过。CDSort 改变了真实 ELF 排位，在压力夹具中移除一个 range thunk，保留独立的 Thumb→ARM interworking thunk。结论适用于这批固定的小型 ELF。Phase 2.2b 尚未启动。[G0 与冻结预算](evidence/2.2a/G0.md) · [测试结果](evidence/2.2a/audit/TEST_RESULTS.md) · [Thunk 分析](THUNK_ANALYSIS.md)

## 四组结果

两套主夹具各复用同一 ET_REL，展开 argv 除下表布局参数外逐项一致。固定 Tizen LLVM/LLD 22.1.8、ARMv7l/Cortex-A9、ICF/GC、emit-relocs、单线程，显式关闭 BP。每组独立链接三次，ELF、map 和诊断文件的 SHA256 逐次一致。[实验配置](evidence/2.2a/g0/experiment.json) · [实际顺序](evidence/2.2a/audit/actual_orders.json)

| 组 | 链接策略 | core .text / ELF B | stress .text / ELF B | stress thunk 数 / B | stress .text padding B | Link wall 中位 ms（core / stress） | Peak RSS 最大 KiB（core / stress） |
|---|---|---:|---:|---:|---:|---:|---:|
| A1 | none | 24 / 1,244 | 16,781,360 / 16,782,720 | 2 / 20 | 4 | 7.574 / 32.836 | 47,504 / 80,396 |
| A2 | CDSort | 24 / 1,244 | 16,781,348 / 16,782,640 | 1 / 10 | 2 | 7.623 / 32.268 | 47,868 / 80,716 |
| B0 | Orderfile，none | 24 / 1,244 | 16,781,360 / 16,782,720 | 2 / 20 | 4 | 7.643 / 33.312 | 47,516 / 80,460 |
| B1 | Orderfile，CDSort | 24 / 1,244 | 16,781,348 / 16,782,640 | 1 / 10 | 2 | 7.662 / 32.137 | 47,872 / 80,788 |

core 四组均无 thunk 和 `.text` padding。stress 的 A2−A1、B1−B0 各为 `.text` −12 B、thunk −1 / −10 B、padding −2 B、ELF −80 B。整段 executable PT_LOAD 的 4K/64K footprint 保持 4,098/257 页，VA 与文件页一致。固定的 `range_src/range_dst` 范围在 A1/B0 各触及两个页，A2/B1 聚在同一页，两种页粒度均如此。这是 ELF 静态 footprint。wall 取 wrapper 启动至链接完成的单调时钟，RSS 用 GNU time，三次小样用于量级和资源核查。[完整布局指标](evidence/2.2a/audit/LAYOUT_COMPARISON.tsv) · [体积门禁](evidence/2.2a/audit/gates.tsv)

## 排序及 CGProfile 证据

- core 原始对象含 **7 条记录、14 条 R_ARM_NONE、总权重 1,304**。原始数组、最终 map 与 ICF/GC 回执交叉绑定。两条 `hot_from→hot_to` 合成 **1,280**。其余分为两个 self、一个 zero、一个跨输出及一个 GC 死端点。A1 的 `hot_from,cold_gap,hot_to` 变为 A2 的相邻热块。B0 保持未排序残余，B1 保持 `pin_right,pin_left` 显式顺序，同时改变残余热块。相同无图对象的 A1/A2 ELF 逐字节相同。[输入重定位](../../PUBLIC_ARCHIVE.md) · [B1 图 JSON](../../PUBLIC_ARCHIVE.md) · [控制结果](evidence/2.2a/audit/controls.json)
- 两套主夹具的 B0/B1 各有三个去重名单条目、两个精确且可排序的命中、一对有效 ISD 内比较、零反序。故意重复与故意缺失告警均出现。在单独的双 ISD 脚本中，权重 1,280 的热边跨 ISD。A2 改变域内位置，两个端点保持在原域。[匹配及告警](../../PUBLIC_ARCHIVE.md) · [跨 ISD 图](../../PUBLIC_ARCHIVE.md)
- 冻结 Validator 对 `-e/-u` 的参数值无法自动推导默认 ISD。本轮单独核对实际 argv、单一 ET_REL、无脚本和默认输出节规则，再提供带 map SHA 的拓扑收据，保留推导来源。Validator 源码哈希未变。内部 CDSort rank 无通用诊断，实际生效由同对象单 flag 对照和空图控制证实。[拓扑收据](../../PUBLIC_ARCHIVE.md) · [Validator 哈希](evidence/2.2a/g0/validator.sha256)

## 测试闭合与执行说明

实物验收覆盖 V01/V09 的显式名单及残余排序、V04/V05 的 GC/ICF、V07 的 ARM ET_REL 输入图、V08/V11 的图过滤及真实跨 ISD、V12 的 range/state 和 ISD 阈值控制。COMDAT/归档提取、Outliner/MFS、ThinLTO/RELA/CREL 图、Temporal BP 和产品采用的原 BLOCKED 范围保留。[测试 JSON](evidence/2.2a/audit/TEST_RESULTS.json) · [测试 TSV](evidence/2.2a/audit/TEST_RESULTS.tsv)

首轮压力链接因对象缺少 `Tag_CPU_arch` 被 LLD 拒绝。保留该轮 3 次汇编、4 次成功链接及 1 次失败链接。补齐 ARMv7 EABI 属性并重新通过本地 G0，随后完成 7 次汇编和 32 次链接。由于 ICF 合并了阈值辅助夹具的相同字节，额外冻结 4 次 ICF-off 控制并复用原对象。有效运行目录约 272 MiB，最大 RSS 80,788 KiB。实际命令、map、stdout/stderr、各次测量与哈希均归档。每组首个 ELF 保留实体，另两次保存相同哈希和独立 map。未执行 WebEngine 全量构建、板测、LLVM 源码修改、BP Replay 或 2.2b。[首轮停止日志](../../PUBLIC_ARCHIVE.md) · [EABI 复核](../../PUBLIC_ARCHIVE.md) · [补充门禁](../../PUBLIC_ARCHIVE.md) · [实物校验清单](evidence/2.2a/artifacts.sha256)

## Phase 2.2b 准入建议

**`CONDITIONAL GO`，等待独立授权。** 建议先锁定同版本的原生 Temporal fixture、profile 字节和可人工核验的 E0/E1/F0 oracle。分别核对离线名单匹配、CDSort 残余与 BP 原生 section 模式，沿用相应 `.text`/thunk 门禁。产品数据、运行时收益与各自的图/trace 来源保留为后续门禁。[执行计划](../phase1/PHASE2_EXECUTION_PLAN.md) · [开放问题](../phase1/OPEN_ISSUES.md)
