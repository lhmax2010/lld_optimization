# LLVM Orderfile v0.2 扩展 PoC 结项

**PASS_WITH_OPEN_ISSUES，v0.2 正式冻结。** 已完成两种生成器、首帧策略、十组真实布局、单一 CABAC 留出、静态自动选择以及 RPi4 的六组 Software-only 试验。主机 QEMU 校验 1,420 帧，真机计时与内存两批各校验 8,052 帧。冻结整改仅重放公开证据和离线统计，v0.1 默认入口、候选名单字节及 ELF/Map 回执保留。 [主机回执](STATIC_VALIDATION_REPORT.md) · [真机验收](REAL_DEVICE_POC_REPORT.md) · [冻结问题](FREEZE_OPEN_ISSUES.md)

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

- **冻结输入下的静态候选 H1**。保留 E1 的 39/4，同一固定图上的距离比 E1 低 10.61%。这张图同时用于 H1 优化和评价，独立泛化尚未验证。产物为 `static-recommended.order`，SHA256 `1db2942c4617346483c14224b2a4d3dcd12ffc7c7e40c40bcc8bc35f6e607a1a`，`board_validated=false`、`runtime_performance=UNKNOWN`。 [静态推荐](STRATEGY_SELECTION_REPORT.md) · [Orderfile](static-recommended.order)
- **真机综合候选 E1（`ffmpeg.order` + CDSort）**。相对 A1，AUD/SVA/CABAC 的目标文件冷态首帧配对中位数分别降低 28.33% / 28.52% / 22.95%，各有 10/10 个先到首帧。G1 与 E1 的冷态区间跨零，证据不足以替换 E1。S1 的单一 CABAC 留出冷态首帧比 E1 慢 12.70%，冻结决策为不采用。 [板端统计](REAL_DEVICE_COMPARISON.tsv)
- **稳态没有确认的赢家**。长视频每组 5 对，E1 相对 A1 的 FPS 和 Total CPU 配对中位数变化为 −0.12% 和 +0.06%。AUD 和 CABAC 暖态首帧均为 INCONCLUSIVE。426 个有效计时样本中 36 个属于 pilot，分析使用 390 个。内存各配对 n=3，仅作描述。 [完整真机报告](REAL_DEVICE_POC_REPORT.md)

## 适用范围

S3 和 H1 板测延期。进入 WebEngine 前，需要与目标产品实际 LLVM/LLD、ABI、ThinLTO/TU 命名和输入节粒度匹配，冻结产品启动与独立留出场景，再核验大 DSO 的 Thunk、ABI/Unwind 与产品板冷暖指标。本例的旧 PMU 正式 A/B 继续 HOLD，软件 PoC 作为本轮独立结论保留。 [复现入口](README.md) · [历史实机计划](../../research/phase3/PHASE3_L3_EXECUTION_PLAN.md)
