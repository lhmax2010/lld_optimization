# LLVM Orderfile Generation Workflow v0.2

**v0.2 已冻结，PASS_WITH_OPEN_ISSUES。** 当前实机综合候选为 E1，使用 `ffmpeg.order` + CDSort。H1 仅保留为冻结 FFmpeg 输入的静态候选，`board_validated=false`、`runtime_performance=UNKNOWN`。G1 的证据不足以替换 E1，S1 因独立 CABAC 留出场景退化而不采用。v0.1 默认入口保持原样。 [执行计划](EXECUTION_PLAN.md) · [静态对照](STRATEGY_COMPARISON.tsv) · [自动选择](STRATEGY_SELECTION_REPORT.md)

## 复现主机实验

复用 v0.1 的输入配置，增加 `WORKFLOW_V01`（保留的完整 v0.1 运行目录）和 `H1_BASELINE`（保留的 Phase 3.3c 运行目录）。输出目录应在 `Orderfile/` 内且尚未创建。

~~~bash
bash Orderfile/workflow/strategy/run.sh auto /path/to/inputs.env Orderfile/strategy-run balanced
python3 -B Orderfile/workflow/strategy/check.py
~~~

| 策略 | 可直接交给 LLD 的输入 | CDSort |
|---|---|---|
| `llvm-bp` | [v0.1 ffmpeg.order](../ffmpeg.order) | E0 off / E1 on |
| `google-cluster` | [google.order](candidates/google.order) | G0 off / G1 on |
| `startup-only` | [startup-bp.order](candidates/startup-bp.order) | S0 off / S1 on |
| `startup-first` | [startup-first.order](candidates/startup-first.order) | S2 on |
| `auto` | [static-recommended.order](static-recommended.order)，仅静态目标选中 H1，`board_validated=false` | on |

`auto` 生成两遍并比对名单，为新候选各链接两遍。它核验 A1/A2/E0/E1/H1 冻结产物，运行 Validator 和 QEMU，用训练启动页与固定调用边筛选，再单列 CABAC 留出结果。候选输出和 G0 回执随每次运行保存。 [生成回执](evidence/generation.json) · [链接/Oracle 回执](evidence/results.json)

只需名单时，可运行生成入口并替换 `--strategy` 为上述四种生成器之一。所选文件写入 `selected.order`。

~~~bash
python3 -B Orderfile/workflow/strategy/generate.py --strategy startup-only \
  --sdk "$TEMPORAL_SDK" --v01 "$WORKFLOW_V01" --out Orderfile/strategy-generate
~~~

归档包含 426 个有效计时样本，其中 36 个为 pilot，探索分析使用 390 个。另有 144 个有效内存和 6 个无效内存样本。冻结复核直接使用保留的 Timing/Memory 原件，重放组装并离线复算统计。 [证据来源与重放](EVIDENCE_PROVENANCE.md) · [真机结果](REAL_DEVICE_POC_REPORT.md) · [最终结项](FINAL_EXTENDED_POC_REPORT.md)
