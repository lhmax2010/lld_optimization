# Standalone v1.0 Freeze Open Issues

**PASS_WITH_OPEN_ISSUES。** 本版本冻结为 FFmpeg 8.0.1 Ubuntu x86_64 的原生 Orderfile 参考实现。所有 P1 均进入冻结门禁。原始名单、205/212 精确匹配结果及 `NOT_MEASURED` 保持原样。

| 项目 | 结论 |
|---|---|
| P1-1 | CLOSED。生成意图、链接尝试、实际文件 SHA 和重算 ABI/布局共同门禁。新候选目录在完整检查后原子发布。 |
| P1-2 | CLOSED。从原始或字节级复现的实际 ELF 复算 .text、代码范围并集、页下限和 16 B 平移分布，同时保留原始静态页数。 |
| P1-3 | CLOSED。单 codec 线程语义已修订，已从独立评审原始 Profile 离线复算固定输入与重新采集的边界。 |
| P1-4 | CLOSED。发布入口落到当前 v1.0 的不可变提交，每个 checkout 同时提供该版本的代码、指南和证据。 |

构建恢复现在隔离未完成的构建目录。封存 tar 在临时目录解包，基线和候选检查通过后才发布。已完成的 prepare/build 阶段无隐式跳过。首次准备记录用户提供的 LLVM 工具和 compiler-rt profile archive 与参考哈希的比较。7 项 Release inline-only 已单独证明。

## v1.1 待办

- 设计每场景多轮重复采集，分离同环境调度和跨环境变化，扩大 workload 多样性。保留当前冻结采集设置。
- 从 Training Map 取实际链入的 compiler-rt archive 路径和哈希。当前只验证工具链可定位的参考 runtime。
- 对所有已加载的 FFmpeg DSO 进行路径、Build ID 和哈希核对。目前运行时实际加载门禁限定于 codec。
- 增加逐函数 FDE 覆盖门禁。当前记录 Unwind 节大小。
- 跨主机工具路径归一化、多 DSO、EFL 和其他组件适配另行立项。运行性能仍待测量。

[验证及边界](VALIDATION.md) · [冻结回归](evidence/freeze/REGRESSION.json)
