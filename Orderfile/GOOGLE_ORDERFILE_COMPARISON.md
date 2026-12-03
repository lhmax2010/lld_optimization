# Chromium Orderfile 与 LLVM Temporal 对照

## 源码、依赖和许可证

核对 Chromium tag **128.0.6613.84**，commit **606aa55c7d687518d34b55accc5a71ea0bd28727**。逐文件 SHA256 已归档。公开复用上游未改动的 `cluster.py`（标准库依赖）及同 revision 的 BSD-3-Clause 许可证。Android runtime、host driver 和内部 Tizen recorder 均以来源及哈希归档。 [源码核验](workflow/evidence/chromium-source.json) · [随附许可证](workflow/vendor/chromium/LICENSE)

| 部位 | 实现与依赖 | PoC 取舍 |
|---|---|---|
| Android Runtime | `base/android/orderfile/orderfile_instrumentation.cc:42–260,268–325,361–364`。bare function entry 记录 hook return 地址，以 text anchors 为基准。每阶段独立原子 bitset 和写入序列，固定容量、输出末端可能丢项。依赖 Chromium Base、library-loader anchors、GN buildflags、文件/日志、线程和 Android dump 场景。 | 采用已有 Tizen port 在真实 ARMv7l QEMU 采集。Android GN/runtime 本身未运行。 |
| Offset 映射 | `tools/cygprofile/process_profiles.py:90–154,169–244,285–325,472–477,539–560` 和 `symbol_extractor.py:16–24,143–171`。按 2 字节索引映射 text-anchor 偏移，处理 Thumb 位、重叠及 zero-size 等情形，选择 primary 名称。依赖同构建 symbol table 及 LLVM 提取工具。 | 复用 Validator 的 ELFReader 和已有 Tizen dump 语义，适配时保留所有冲突候选。对真 Tizen dump 验证，Chromium 十进制格式用真实 ARM ELF 的派生 fixture 验证。 |
| Clustering | `tools/cygprofile/cluster.py:128–223`。默认向后最多 19 个邻居，跨场景合并并用缺距惩罚 1000，按 pair 代价合并 cluster。可选 4 KiB cluster cap。Chromium 外层还有 renderer/browser 分组。 | 使用原版核心 `ClusteredSymbolLists`，保留 decoder 场景，等权。采用原实现的无大小 cap 路径。 |
| 生成与消费 | `orderfile_generator_backend.py` 调用 Android build/install、基准及映射/排序工具，并对无插桩目标检查名单。 | Release 保持原 FFmpeg AutoFDO 对象，仅注入已证实的精确名字。未使用 Android PGO、GN、基准或平台迁移数据。 |

[Runtime 源码](https://chromium.googlesource.com/chromium/src/+/606aa55c7d687518d34b55accc5a71ea0bd28727/base/android/orderfile/orderfile_instrumentation.cc) · [Offset processor](https://chromium.googlesource.com/chromium/src/+/606aa55c7d687518d34b55accc5a71ea0bd28727/tools/cygprofile/process_profiles.py) · [符号提取](https://chromium.googlesource.com/chromium/src/+/606aa55c7d687518d34b55accc5a71ea0bd28727/tools/cygprofile/symbol_extractor.py) · [Clustering](https://chromium.googlesource.com/chromium/src/+/606aa55c7d687518d34b55accc5a71ea0bd28727/tools/cygprofile/cluster.py) · [Chromium 流程](https://chromium.googlesource.com/chromium/src/+/606aa55c7d687518d34b55accc5a71ea0bd28727/docs/orderfile.md)

现有 Tizen recorder 使用每个 DSO 的 ELF header 作基准、清除 Thumb 位、按 2 B 粒度首次记录、独立保存 phase 与丢失上限。本次在完整 H.264 最小训练闭包复用 recorder，初始化与卸载的 dump 路径为本地 scratch，运行时原 phase 全是 0。phase 0/1 的业务区分采用既有 DSO marker。采集实验单线程，Android 多进程、Tizen 控制线程的中途切相以及多线程完整性仍未验收。 [运行及哈希](workflow/evidence/capture.json) · [阶段语义](workflow/evidence/capture-semantics.json)

## 交叉对照归因

T 表示已冻结 LLVM Temporal，C 表示实际新采集的 Tizen Chromium-style offset。两者使用同样的 2 个解码场景、精确匹配后共同的 194 个名字、同一 Release、CDSort OFF。两场景的投影集合各自相同，first-seen 排列有 **113/187 和 98/172** 个位置不同。四组均计算固定 87 边和全部 158 启动函数。 [身份覆盖](workflow/evidence/identity.json) · [投影 T](workflow/evidence/matrix/T.json) · [投影 C](workflow/evidence/matrix/C.json)

| 对照 | 加权 caller 中点到 callee 起点距离变化 | 固定 4/64 KiB 启动页 |
|---|---:|---|
| 固定 T，Offline BP → Chromium Clustering | +5,109.22 B（+2.369%） | 42/6 → 42/6 |
| 固定 C，Offline BP → Chromium Clustering | +5,099.08 B（+2.364%） | 43/6 → 42/6 |
| 固定 Offline BP，T → C | +10.88 B（+0.005%） | 42/6 → 43/6 |
| 固定 Chromium Clustering，T → C | +0.74 B（+0.00033%） | 42/6 → 42/6 |

本组的全图差异集中在生成器选择。采集侧变化同时包含插桩生成的机器码、first-hit 粒度和采集语义差异，当前设计未单独归因到某一个 runtime 机制。Chromium Clustering 的代码尺寸结果也有取舍，.text 比对应 BP 大 64 B，实际 ELF 小 64 B，hot80 的 64 KiB 页从 6 增至 8。产品基线 E0/E1 仍占优，运行时收益保持 UNKNOWN。 [测量 TSV](WORKFLOW_COMPARISON.tsv) · [真实链接数据](workflow/evidence/release-results.json)
