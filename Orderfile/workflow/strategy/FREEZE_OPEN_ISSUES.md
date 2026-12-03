# v0.2 冻结验收与开放问题

独立验收为 **PASS_WITH_OPEN_ISSUES**，无 P0。P1-1 已关闭，H1 静态导出与 E1 实机候选分别命名。P1-2 已关闭，公开 RAW 和合并 JSON 可从原件逐字节重放，无法取得的执行源码快照保留审计状态。 [策略说明](STRATEGY_SELECTION_REPORT.md) · [证据说明](EVIDENCE_PROVENANCE.md)

| 开放项 | 冻结时的证据边界 |
|---|---|
| 历史 Timing 驱动 | 中间版 `device.py` 原件未保留，标为 `HISTORICAL_SOURCE_UNAVAILABLE`。实际 RAW、部署、Oracle 与清理回执保留。 |
| 独立泛化与静态 H1 | H1 使用同一固定图优化与评价，曾对 CGProfile CABAC 边设置门禁。只有一个 CABAC 留出样本，H1 实机结果为 UNKNOWN。 |
| 实机结论范围 | 单板软件测量，硬件 PMU HOLD。DVFS 未锁定，统计未做多重比较校正，内存各 n=3、稳态各 n=5。暖态边缘差异与稳态收益尚不确定。 |
| 可移植性与实验范围 | S0/S1 的文本转换绑定 LLVM 22.1.8 格式。S3 和 H1 实机实验延期，其他组件的符号身份、节粒度和 Thunk 准入未验证。 |

本轮在 v0.2 冻结处结束。
