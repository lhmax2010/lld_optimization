# LLVM Orderfile v0.2 扩展 PoC 结项

**PASS_WITH_OPEN_ISSUES。** 已完成相同真实 Temporal Trace 的两种生成器对比、首帧策略、十组真实布局、独立 CABAC 留出、静态自动推荐，以及指定 RPi4 的六组 Software-only 试验。主机 QEMU 校验 1,420 帧，真机计时与内存两批各校验 8,052 帧。v0.1 默认入口和结果保留。 [主机回执](STATIC_VALIDATION_REPORT.md) · [真机验收](REAL_DEVICE_POC_REPORT.md)

## 策略对比

| 变体 | 训练启动 VA 4/64 KiB | CABAC 留出 VA 4/64 KiB | 固定图加权中点距离 B |
|---|---:|---:|---:|
| A1 | 84/20 | 99/21 | 150,991.75 |
| A2 | 90/20 | 102/21 | 33,781.35 |
| E0 | 39/4 | 57/7 | 214,301.98 |
| E1 | 39/4 | 58/8 | 39,035.61 |
| H1 | 39/4 | 57/8 | 34,894.88 |
| G0 | 41/4 | 57/7 | 213,357.59 |
| G1 | 41/4 | 58/8 | 38,093.85 |
| S0 | 39/4 | 62/13 | 292,893.21 |
| S1 | 39/4 | 64/10 | 38,717.99 |
| S2 | 39/4 | 58/8 | 39,035.61 |

全量 BP 和 Chromium Clustering 的最终名单均为同一 199 个精确符号。Google 在本例缩短固定图距离约 0.44%（关 CDSort）和 2.41%（开 CDSort），训练集多两个 4 KiB 启动页。仅开启 Orderfile 的 E0 改善启动覆盖与受控文件冷态首帧，独立 CDSort 的 A2 则获得最短图距离。S1 释放 41 个显式名的残余约束，缩短图距离约 0.81%，CABAC 留出页与实机首帧均较 E1 回退。S2 真实链接与 E1 字节一致。 [完整量化 TSV](STRATEGY_COMPARISON.tsv) · [生成策略](GOOGLE_GENERATOR_ANALYSIS.md) · [阶段策略](PHASE_AWARE_ORDERFILE_REPORT.md)

## 实机决策

- **静态平衡首选 H1**。保留 E1 的 39/4，图距离比 E1 低 10.61%。静态自动推荐产物为 `recommended.order`，SHA256 `1db2942c4617346483c14224b2a4d3dcd12ffc7c7e40c40bcc8bc35f6e607a1a`。H1 本轮未上板。 [静态推荐](STRATEGY_SELECTION_REPORT.md) · [Orderfile](recommended.order)
- **真机综合候选 E1**。相对 A1，AUD/SVA/CABAC 的冷态首帧配对中位数分别降低 28.33% / 28.52% / 22.95%，暖态驻留也下降。G1 的 CABAC 冷态中位数最低（103.37 ms），与 E1 的配对区间跨零。S1 的 CABAC 冷态首帧比 E1 慢 12.70%。G1 没有充分证据替换 E1。 [板端统计](REAL_DEVICE_COMPARISON.tsv)
- **稳态没有确认的赢家**。长视频每组 5 对，E1 单组 FPS 中位数最高的同时，其对 A1 的配对中位数变化为 −0.12%。CPU、内存和 faults 保留独立口径。硬件 PMU 不可用，结果适用于该板、该配置和所测场景。 [完整真机报告](REAL_DEVICE_POC_REPORT.md)

## 适用范围

S3 和 H1 板测延期。进入 WebEngine 前，需要与目标产品实际 LLVM/LLD、ABI、ThinLTO/TU 命名和输入节粒度匹配，冻结产品启动与独立留出场景，再核验大 DSO 的 Thunk、ABI/Unwind 与产品板冷暖指标。本例的旧 PMU 正式 A/B 继续 HOLD，软件 PoC 作为本轮独立结论保留。 [复现入口](README.md) · [历史实机计划](../../research/phase3/PHASE3_L3_EXECUTION_PLAN.md)
