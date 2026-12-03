# 独立 CABAC 启动覆盖

用同一 v0.1 Temporal DSO 和标记增强的 H.264 oracle，在 QEMU 两次运行公开 FATE `CABASTBR3_Sony_B.jsv`。两次均匹配 25 帧 I420 参考，raw 和 trace 字节一致。名单、候选集合和选择规则先冻结，留出 trace 单独进入布局评价。 [候选冻结](evidence/candidate-freeze.json) · [留出采集](evidence/holdout.json)

首帧前观察到 201 个函数，**189** 个唯一正大小 Release 绑定（94.03%）。全程 237 个中 **223** 个绑定（94.09%）。首帧前和全程分别有 12、14 个未入评价。未插桩 ARM/NEON 汇编及未解析身份覆盖为 UNKNOWN。各组分别对共同的 189／223 个函数使用实际区间计算 VA 和文件页。 [逐项身份](evidence/holdout-identity.tsv) · [覆盖对照](HOLDOUT_LAYOUT_COMPARISON.tsv)

E1 和 G1 的首帧前 VA 为 **58/8**（4/64 KiB），H1 为 **57/8**，S1 为 **64/10**，A1 为 **99/21**。S1 全程为 **81/15**，E1 为 **63/9**。 [详细 VA/文件页](HOLDOUT_LAYOUT_COMPARISON.tsv)

独立覆盖只采集一个 25 帧 CABAC 输入。H1 的旧优化门禁已使用 CGProfile 的 CABAC 关键边，评估使用同一固定图距离。该留出 trace 未参与生成或排名，H1 在该场景的表现仍带有先验选择，跨输入和工作负载的泛化尚待验证。 [H1 历史门禁](../../research/phase3/H1_REAL_LINK_REPORT.md)
