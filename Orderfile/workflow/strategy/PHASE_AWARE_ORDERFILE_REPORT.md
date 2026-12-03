# 首帧感知 Orderfile

S0/S1 从 AUD1/SVA1 各自截取首帧 marker 之前的 156/163 项（含 open marker）。从 LLVM 22.1.8 的真实 merge 文本导出仅替换两个 trace 序列，保留权重、trace 数和真实计数记录。重新导入后，`show` 给出两个精确前缀，文本二次导出与截取输入逐字节一致。随后调用 `llvm-profdata order`，过滤 marker 和内联项，得到冻结的 158 条。派生索引仅用于 order。 [LLVM writer](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/ProfileData/InstrProfWriter.cpp) · [证据](evidence/generation.json) · [名单](candidates/startup-bp.order)

S0/S1 保留 39/4 的训练启动页。S0 的图距离较 E0 增加 **36.67%**。S1 较 E1 降低 **0.81%**，`.text` 少 16 B。CABAC 留出启动页从 58/8 增至 64/10，权重 324 的 CABAC 边中点距离从 32,044 增至 36,480 B。

S2 对完整 BP 做稳定分组，启动函数居前，两组内部维持原顺序。该输入的完整 BP 已具有同一 158 名启动前缀，S2 与 E1 的 Orderfile、ELF 和 Map 均字节一致。S3 延期。 [各组对照](PHASE_AWARE_COMPARISON.tsv) · [S2 名单](candidates/startup-first.order)
