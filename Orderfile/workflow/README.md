# Unified Orderfile Workflow v0.1

Python 3.11+ 标准库，LLVM 22.1.8。路径以本目录为起点。 [设计](../UNIFIED_WORKFLOW_DESIGN.md) · [Chromium 实现与对照](../GOOGLE_ORDERFILE_COMPARISON.md) · [PoC 结论](../UNIFIED_WORKFLOW_POC_REPORT.md)

## 检查 CLI 与公开复跑

```bash
python3 -B workflow.py --help
bash replay.sh --public
```

公开复跑用 PATH 中的 LLVM 22.1.8 llvm-profdata。也可导入 Phase 3.2a ARM SDK 的 TEMPORAL_SDK 环境变量，通过 QEMU 使用同版工具。它从公开的两份真实投影重生成四份名单，并逐字节比较已归档结果。公开环境会跳过依赖内置 symbol table 的原 ARM ELF 测试。单独测试 Chromium 后端不需要 LLVM。 [自动报告](evidence/MEASURED.md) · [验证记录](evidence/test-results.json)

```bash
python3 -B workflow.py generate --backend chromium --trace evidence/matrix/T.json --out /tmp/temporal-cluster.order
python3 -B workflow.py strategy cdsort
python3 -B workflow.py strategy h1
```

- `adapt-temporal` 接受 `llvm-profdata show --binary-ids --temporal-profile-traces` 文本及场景顺序。
- `adapt-offsets` 使用 `--format tizen|chromium`、`--elf`、`--elf-sha256` 和一个或多个 `--recording scene:run:phase:path`。上游格式默认使用 `linker_script_start_of_text`。原始 phase、业务 marker 派生 phase、未解析项分别保留。单纯已有名单可用 `adapt-orderfile`。
- `matrix-inputs` 将两路 profile 投影至共同精确 Release 名字。也可对已证明的 `symbol_lists` 直接使用 `generate`。LLVM adapter 生成的 proftext/profdata 仅用于 Offline BP。它使用占位 counter，不能作编译 PGO 输入。
- `strategy orderfile --order FILE [--cdsort]` 输出 LLD 参数。H1 输出锁定 FFmpeg E1 用的现有名单及 CDSort 参数。生产构建请由调用方验证实际消费目标。 `validate --manifest FILE --out DIR` 委托原 Validator v0。

## 受控全流程复现

需获准使用原 FFmpeg 最小训练树、Tizen recorder、匹配 ARM SDK、冻结 Release 构建树/对象及公开 FATE 样本。为下列环境变量准备路径，然后运行 **`bash replay.sh`**。命令先核对原 Timeline profile，再执行已授权的最小 capture 增量构建、转换、四路生成、固定 Release 重链接和报告。实验复用旧空暂存路径以保持 LLD 参数可比。

| 环境变量 | 原件 |
|---|---|
| ALIGNED_TRAINING | Phase 3.2b-1R 工作目录，含 build、collection、rebuild-receipt.json |
| TEMPORAL_SDK | Phase 3.2a 隔离 ARM SDK，含 sysroot 和 resource |
| TIZEN_RECORDER | G0 锁定的 Tizen `tizen_src/orderfile/orderfile_instrumentation.cc` |
| RETAINED_EVIDENCE | 原 Phase 3 evidence 根，含完整 G0 与 Release 输入收据 |
| E1_BASELINE | 原 E1 三次链接的保留目录 |
| HELD_OUT | 公共 CABAC 样本目录，训练排除 |
| DECODE_RELEASE | 已归档 SHA 的 ARM oracle launcher |

[采集/链接预算和门禁](evidence/g0.json) · [自动化 TSV](../WORKFLOW_COMPARISON.tsv) · [原 Vendor 许可](vendor/chromium/LICENSE)
