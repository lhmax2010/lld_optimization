# Phase 3.3b · 离线布局模型核验

## 输入锁与证据等级

原始 Map/ELF 来自既有 Phase 3.1、3.2b-2a 及 3.2b-2b，与每组历史三次链接 SHA256 匹配。只读抽取将每个普通输入节编码成 E1 地址序的整数 ID，用其原始 Map 标签跨四组关联。四组 4,564 个标签均唯一，节长、对齐和节集合完全相同。原始地址、大小、对齐和单一 executable PT_LOAD 为直接证据。冻结名单通过 ET_REL/Map/ELF 证据绑定 199 个独立节。158 个首帧前函数保留各自的节内偏移和字节范围。 [冻结快照](evidence/3.3b/input-hashes.json) · [ELF 身份](evidence/3.3b/artifact-metadata.json) · [前缀与函数锚点](evidence/3.3b/explicit.tsv) · [已有实物回执](evidence/3.2b2b/repeatability.json)

| 输入 | 直接证据与用途 |
|---|---|
| 4,564 节 × 4 组 | 同名 Map 输入节的原始 VA、大小和对齐。普通节对齐分布为 4 B 有 4,367 个，8 B 有 70 个，16 B 有 123 个，32 B 有 3 个，64 B 有 1 个。匿名 ID 只表示本次快照。 |
| 合成尾部 | 四组皆有一段 .text.thunk，观察在普通节之后，对齐 4 B，长度 264 B。它占固定模型尾槽。 |
| 起点 | A1/E0 的 .text VA/文件偏移为 580,288/576,192，A2/E1 为 580,352/576,256。每组从自己的已观察起点复算。H1 与 Stable Pull 锁 E1 起点。 |
| 图与页面 | 87 条有效边权重合计 1,306，最高权重 324 的 CABAC 单独跟踪。热点为已冻结的 12 条边、16 个端点节、权重 1,060。158 个启动函数的大小并集为 156,428 B。 |

[匿名输入节](evidence/3.3b/sections.tsv) · [图快照](evidence/3.3b/edges.tsv) · [原始图权重索引](evidence/3.2b2b/fixed-graph.json)

## 地址模拟和验证

对四组历史布局，取各自节顺序和 .text 基址作为起点。放置每个节时按其 Map 对齐补齐游标，再加该节大小。最后放置固定合成尾槽。独立比较每个预测 VA、synthetic 地址、padding 总和及 .text 终点与旧证据。逐边核对 caller/callee 的起点距、历史有向中点距（caller 偏移为节大小除二向上取整）、精确双中心距及区间 gap。比较采用同一固定分母，模型内部以双倍整数保存双中心距离。

页统计使用半开范围。用 exec PT_LOAD 的 `p_offset + (VA − p_vaddr)` 投影至文件，4 KiB 和 64 KiB 分别对页区间求并集。比较固定前缀的全部函数、启动函数、热点图端点和全部图端点，四组各 16 个集合/坐标/粒度页计数逐项等于历史证据。固定函数范围与图端点的字节并集也吻合。 [实现](startup_layout/simulate.py) · [误差与地址校验](evidence/3.3b/model-validation.json)

| 组 | 节地址比对 / 不同 | 未满足对齐 | padding 实际/复算（B） | 启动页 4 KiB VA/文件 | 启动页 64 KiB VA/文件 | 每边四口径最大差 |
|---|---:|---:|---:|---:|---:|---:|
| A1 | 4,564 / 0 | 0 | 1,098 / 1,098 | 84 / 84 | 20 / 20 | 0 B |
| A2 | 4,564 / 0 | 0 | 1,098 / 1,098 | 90 / 90 | 20 / 21 | 0 B |
| E0 | 4,564 / 0 | 0 | 1,050 / 1,050 | 39 / 39 | 4 / 4 | 0 B |
| E1 | 4,564 / 0 | 0 | 1,034 / 1,034 | 39 / 39 | 4 / 4 | 0 B |

## 外推误差与 UNKNOWN

- **重建误差为零，预测误差为 UNKNOWN。** 校准用已有组的顺序、.text 基址和合成尾段大小。H1 只重排现存节并固定 E1 基址、ISD、代码大小、file/VA 差与合成尾段。若实际链接的 EHABI 合并、脚本、中插、RELRO、PT_LOAD 或分支落点发生变化，.text 起点、文件页和合成段可能变化。
- H1 的预测 padding、.text、热点页和距离均为 **MODEL_ONLY**。新 thunk 插入、ARM/Thumb 状态转换、动态重定位及 unwind/ABI 一致性、最终 ELF 大小和文件布局均为 **UNKNOWN**。冻结组的 264 B、22 个 interworking thunk 可作为未来差异归因基线。
- 权重和距离属于静态代理。实际运行时频次、callsite 执行、命中缓存、首帧、RSS/PSS 和 faults 均为 **UNKNOWN**。 [E1 产物报告](PHASE3_2B2B_E1_REPORT.md) · [实机准入](PHASE3_L3_EXECUTION_PLAN.md)

## 可复现性

10 个单元/夹具测试通过，另有篡改夹具 SHA 拒绝。两次模拟用不同 PYTHONHASHSEED，校准 JSON、模拟 JSON、比较 TSV 和匿名顺序 TSV 均逐字节一致。对保留 Map/ELF 的再抽取重现 4 个输入文件。读原始 ET_REL 的 rank 证据复验逐字节一致。公开模拟可使用匿名快照独立重跑。 [测试收据与 SHA256](evidence/3.3b/test-results.json) · [运行命令](evidence/3.3b/REPLAY.md)
