# Profile 能力矩阵

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

| 能力 | 原始采样应保留 | 消费/验证限制 |
|---|---|---|
| 时间、线程、生命周期 | timestamp、PID/TID、fork/exit、事件时钟 | 聚合 sample profile 无法恢复跨线程完整顺序 |
| 地址与身份 | IP、MMAP/MMAP2、Build ID、映射偏移 | 同一进程的目标归属需核验 |
| 边 | Call Chain/Branch Trace、事件和栈能力 | IP-only 样本可给热度，真实调用边保持 UNKNOWN |
| 窗口与覆盖 | 业务 phase、独立分母、lost/截断、留出场景 | 首次观测只代表采样范围 |
| Traces | retained/seen、reservoir、长度、合并顺序 | 与 Temporal IRPGO 的真实首执行 trace 分开验证 |

ARMv7l 和 AArch64 分别核对现成采集格式、ABI 和事件能力。 [数据工作流](UNIFIED_PROFILE_WORKFLOW.md) · [Temporal 验证](../phase2/TEMPORAL_PROFILE_VALIDATION.md)
