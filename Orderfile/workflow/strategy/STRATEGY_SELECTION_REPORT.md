# 固定门禁下的策略推荐

先验证函数身份、ABI、Unwind、Thunk、尺寸、实际链接顺序与 QEMU oracle。对照一并进入 Pareto 筛选，A2、H1、S1 位于以训练 VA 页、固定图距离和 `.text` 计量的前沿。A1/A2 无显式名单。CABAC 留出及真机数据独立报告。 [选择规则](policy.json) · [推荐回执](evidence/strategy-selection.json)

| 目标 | 选择顺序 | 首选 Orderfile |
|---|---|---|
| `startup` | 4/64 KiB VA 与文件页，再按距离和 `.text` | H1 |
| `balanced`（默认） | VA 与文件页均不超过 E1 的 39/4，按距离、启动页及 `.text` | H1 |
| `distance` | 距离，再按 `.text` 与启动页 | H1 |

**静态平衡推荐 H1**，名单 SHA256 为 `1db2942c4617346483c14224b2a4d3dcd12ffc7c7e40c40bcc8bc35f6e607a1a`，使用 CDSort。H1 保有 39/4 训练启动页，较 E1 降低固定图距离 **10.61%**。原研究单列三条退化 R→O 边。新候选内的平衡首选 S1 在留出集较 E1 多 6/2 个启动页。v0.1 默认策略保持冻结。 [推荐名单](recommended.order) · [H1 真实链路](../../research/phase3/H1_REAL_LINK_REPORT.md)
