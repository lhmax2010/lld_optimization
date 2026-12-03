# FFmpeg LLVM Orderfile Workflow PoC

在保留的 FFmpeg 8.0.1 ARMv7l H.264 构建中，从源码重编 93 个 Temporal C TU，运行训练并生成新 profraw。随后用 LLVM 22.1.8 直接 merge/order，校验完整符号名与 TU，生成 `ffmpeg.order`。Release 链接复用锁定的 AutoFDO 对象。 [实际名单](ffmpeg.order) · [A1/A2/E0/E1 对照](LLVM_ORDERFILE_COMPARISON.tsv) · [结果](REPORT.md)

## 一键运行

从本目录复制配置模板，填入 Phase 3 保留原件的绝对路径。使用 Python 3.11+、QEMU ARM user-mode、strace 和匹配的 Tizen Clang/Compiler-RT 22.1.8 SDK。链接器和工具哈希由 G0 核查。

```bash
cp llvm/inputs.env.example inputs.env
bash run.sh inputs.env
```

| 配置 | 输入 |
|---|---|
| TEMPORAL_BASELINE | 3.2b-1 原训练目录，含源码链接、已配置 H.264 构建、编译日志及 FATE 输入/launcher |
| TEMPORAL_SDK | 3.2a 原 ARMv7l SDK 的 sysroot 和 resource directory |
| RELEASE_EVIDENCE | 原 FFmpeg Phase 3 evidence，含 Release 对象/工具锁及 A1、A2 回执 |
| E1_BASELINE | 原 E1 三次链接的保留目录 |
| HELD_OUT_COLLECTION | 公共 CABAC 样本目录，用于 Release 功能 oracle |
| DECODE_RELEASE | 原 Phase 3 ARM 逐帧校验 launcher |

命令在 fresh scratch 完成训练、profile 和 Release 输出。A1、E0、E1 各新链接一次。A2 从同一冻结闭包的历史 ELF/Map 核对后纳入 TSV。每个训练场景的两份独立 raw profile 留在输出的 `collection/`，对应 metadata 写入 `evidence/{AUD,SVA}-scenario.json`。模板中的路径需要有受控原件，公开仓库提供脚本和哈希。

E0 使用 `-Wl,--symbol-ordering-file=ffmpeg.order`，CDSort OFF。E1 同用新名单并启用 `-Wl,--call-graph-profile-sort=cdsort`。原 Phase 3 的 ASM 产物及 libavutil 沿用，H1 保留在历史结果。 [G0](llvm/g0.json) · [H1 历史结论](../research/phase3/H1_REAL_LINK_REPORT.md)

仅复核公开产物和归档测试结果时运行：

```bash
python3 -B llvm/check.py
```
