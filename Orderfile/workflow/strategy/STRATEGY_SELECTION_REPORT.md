# 固定门禁下的策略推荐

先验证函数身份、ABI、Unwind、Thunk、尺寸、实际链接顺序与 QEMU oracle。对照一并进入 Pareto 筛选，A2、H1、S1 位于以训练 VA 页、固定图距离和 `.text` 计量的前沿。A1/A2 无显式名单。CABAC 留出及真机数据独立报告。 [选择规则](policy.json) · [推荐回执](evidence/strategy-selection.json)

| 目标 | 选择顺序 | 首选 Orderfile |
|---|---|---|
| `startup` | 4/64 KiB VA 与文件页，再按距离和 `.text` | H1 |
| `balanced`（默认） | VA 与文件页均不超过 E1 的 39/4，按距离、启动页及 `.text` | H1 |
| `distance` | 距离，再按 `.text` 与启动页 | H1 |

**静态平衡候选为 H1。** `static-recommended.order` 的 SHA256 为 `1db2942c4617346483c14224b2a4d3dcd12ffc7c7e40c40bcc8bc35f6e607a1a`，配合 CDSort 使用，`board_validated=false`、`runtime_performance=UNKNOWN`。H1 保有 39/4 训练启动页，较 E1 降低固定图距离 **10.61%**。其优化与评价使用同一 87 边加权距离，结果只说明冻结图上的改善。H1 调参时已考虑 CGProfile 的 CABAC 关键边，本轮只有一个 CABAC 留出样本，独立泛化仍待验证。 [静态名单](static-recommended.order) · [H1 真实链路](../../research/phase3/H1_REAL_LINK_REPORT.md)

**实机综合候选为 E1（`ffmpeg.order` + CDSort）**。G1 的实机证据不足以替换 E1。S1 在单一 CABAC 留出集的启动页和板端首帧均较 E1 回退，冻结决策为不采用。 [E1 名单](../ffmpeg.order) · [实机对照](REAL_DEVICE_POC_REPORT.md)
