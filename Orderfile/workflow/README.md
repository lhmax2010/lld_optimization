# FFmpeg LLVM Orderfile Generation Workflow v0.1

**已冻结，PASS_WITH_OPEN_ISSUES。** 工作流基于保留的 FFmpeg 8.0.1 ARMv7l H.264 构建，从源码重编 93 个 Temporal C TU，训练生成 profraw，经 LLVM 22.1.8 merge/order 和符号身份检查生成 `ffmpeg.order`。Release 链接复用锁定的 AutoFDO 对象。归档包含各阶段回执，完整入口日志缺少可归档原件。 [实际名单](ffmpeg.order) · [实验验收](REPORT.md) · [v0.2 TODO](V0.2_TODO.md)

固定输入下，纯 Orderfile 使 4 KiB/64 KiB 启动页减少 **53.57%/80%**，加权调用距离增加 **41.93%**。单独启用 CDSort 使距离减少 **77.63%**。组合 E1 相对 A1 保持相同启动页降幅，距离减少 **74.15%**，相对只启用 CDSort 的 A2 则增加 **15.55%**。这些是静态布局指标，实机性能为 **UNKNOWN**。 [四组对照 TSV](LLVM_ORDERFILE_COMPARISON.tsv)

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

固定输入的 ELF 或 Map 哈希与冻结基线不符时，工作流以失败结束。报告阶段也要求四组均有明确的字节一致证据。以下命令离线复核归档及门禁的缺失和失配分支。

```bash
python3 -B llvm/check.py
```
