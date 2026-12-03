# Phase 3.3c · H1 模型预测误差

本轮直接比较 Phase 3.3b 冻结的 H1 顺序和地址预测，与原 LLD 22.1.8 生成的首个 R-H1 Map/ELF。另两次链接的 ELF 和 Map 与首个逐字节相同。按旧 R-E1 的唯一输入节标签关联四组既有档案和 R-H1，节大小、对齐和集合一致。 [冻结模型](evidence/3.3b/simulation.json) · [新链接回执](evidence/3.3c/repeatability.json)

| 预测量 | 验证范围 | 实际减预测 |
|---|---|---:|
| .text 起始 VA | 580,352 | 0 B |
| 输入节顺序 | 4,564 节全部位置 | 0 节错位 |
| 输入节 VA | 4,564 节全量 | 0 节地址不同，最大绝对误差 0 B |
| 固定前缀 | 199 节顺序和每节地址 | 0 节不同 |
| thunk 合成尾槽 | 起点 3,952,816，模型大小 264 B | 0 B |
| padding 与 .text 大小 | 1,034 / 3,372,728 B | 0 / 0 B |
| 调用边距离 | 87 边逐条比较起点、历史中点、双中心和区间 gap | 各最大绝对误差 0 B |
| 静态页 | 启动 158 函数、全部 199 函数、hot80 端点及全图端点，各 4/64 KiB，VA/文件 | 最大差 0 页 |

相对 E1 有 72 个节的 VA 改变，最大绝对位移 93,096 B。预测与真实链接一致证明该 H1 排位在本次连接闭包可表达。 [误差及位移数据](evidence/3.3c/placement.tsv) · [逐项量化](H1_REAL_LINK_COMPARISON.tsv)

## 模型范围外的实际变化

实际 R-H1 的 .ARM.exidx 由 10,944 增至 10,960 B，索引多两条。第一个只读 PT_LOAD 的文件大小由 0x8cadc 增至 0x8caec，后续可执行 PT_LOAD 仍由文件偏移 0x8cb00 起始。新增 16 B 落在原来该偏移前的文件间隔内。两个归档的整个 ELF 均为 23,422,660 B。EHABI 描述按各输入节相对位置比较，4,564 个覆盖均相同。这些结构由实际链接读取。3.3b 模拟只锁定 .text 起点和尾槽来预测普通节和页范围。 [E1 段表](evidence/3.2b2b/R-E1/program-headers.txt) · [H1 段表](evidence/3.3c/program-headers.txt) · [实际归一化结果](evidence/3.3c/static.json)

跨区和 CABAC 度量仍是基于输入节地址和固定 SampleProf 导出图的代理。现有 QEMU 证据覆盖功能和加载行为。物理页触达、缺页、CPU、cache、功耗及业务收益保持 UNKNOWN。 [功能与实际准入](H1_REAL_LINK_REPORT.md) · [实机计划](PHASE3_L3_EXECUTION_PLAN.md)
