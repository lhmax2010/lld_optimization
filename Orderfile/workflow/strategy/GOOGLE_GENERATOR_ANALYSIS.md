# 同一 Temporal Trace 的 Chromium Clustering

复用 Chromium tag `128.0.6613.84`、commit `606aa55c7d687518d34b55accc5a71ea0bd28727` 的原版 `Clustering.ClusteredSymbolLists`。从上游复核的 `cluster.py` 和 LICENSE SHA256 均与仓内版本相同。运行依赖为 Python 标准库。 [上游 cluster.py](https://raw.githubusercontent.com/chromium/chromium/606aa55c7d687518d34b55accc5a71ea0bd28727/tools/cygprofile/cluster.py) · [许可证](../vendor/chromium/LICENSE) · [来源哈希](evidence/generation.json)

AUD1 的 200 次首次观测与 SVA1 的 185 次分别输入。两个场景各给一条等权列表，保留 TU 限定身份。算法用后续最多 19 个邻居和缺距惩罚 1000 合并邻居代价，按代价合并符号簇并展平。传入 `size_map=None`，采用上游无尺寸上限的路径。排序完成后排除四个业务 marker 和四个 Release 内联身份，得到 199 条精确名单。LLVM 全量 BP 从相同两份真实 profraw merge/order 后执行同样排除。既有 Chromium Runtime 不参与采集。 [生成代码](generate.py) · [名单](candidates/google.order)

G0 相对 E0 的固定图距离降低 **0.44%**，4 KiB 训练启动覆盖从 39 增至 41 页。G1 相对 E1 的距离降低 **2.41%**，同样多 2 个 4 KiB 页，`.text` 多 64 B。CABAC 留出集在同 CDSort 配对下的启动 VA 页数相等。 [四组原值](STRATEGY_COMPARISON.tsv)
