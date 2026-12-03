# FFmpeg Orderfile 策略最终对照

E1（`ffmpeg.order` + CDSort）是当前实机综合候选。H1 只用于冻结 FFmpeg 输入的静态排序，`board_validated=false`、`runtime_performance=UNKNOWN`。G1 证据不足以替换 E1，S1 在单一 CABAC 留出上回退，冻结决策为不采用。v0.1 默认入口保留。 [结项报告与完整对照](FINAL_EXTENDED_POC_REPORT.md) · [真实设备结果](REAL_DEVICE_POC_REPORT.md)
