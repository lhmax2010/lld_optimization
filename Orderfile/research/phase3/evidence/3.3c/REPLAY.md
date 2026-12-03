# Phase 3.3c · R-H1 复验

以下从 Orderfile/research/phase3/ 执行。公开目录保存原参数的脱敏副本、命令与产物的哈希、模型及审计数据。真实重链接依赖获准使用的 Phase 3 原始工作区、保留的 E1 三次链接产物和锁定的 ARM SDK。新链接须获得相应授权。已封存的 H1 名单可使用本目录的文本直接复核。

```bash
set -euo pipefail
# 在受控工作环境设置 retained_evidence 和 baseline_run
h1_run=$(mktemp -d)
python3 -B h1_real/run_h1.py --retained "$retained_evidence" --baseline "$baseline_run" --work "$h1_run"
cmp evidence/3.3c/H1.order "$h1_run/H1.order"
python3 -B h1_real/run_h1.py --retained "$retained_evidence" --baseline "$baseline_run" --work "$h1_run" --link 1
python3 -B h1_real/audit_h1.py --retained "$retained_evidence" --baseline "$baseline_run" --work "$h1_run"
for repetition in 2 3; do
  python3 -B h1_real/run_h1.py --retained "$retained_evidence" --baseline "$baseline_run" --work "$h1_run" --link "$repetition"
done
cmp evidence/3.3c/placement.tsv "$h1_run/placement.tsv"
cmp evidence/3.3c/static.json "$h1_run/static.json"
cmp H1_REAL_LINK_COMPARISON.tsv "$h1_run/H1_REAL_LINK_COMPARISON.tsv"
```

G0 复用 E1 已存在的空暂存输出槽，并在每次链接后将输出移入独立目录，保证原 argv 除名单之外的字节一致。若已存在输出，先查明占用。真实产物位于受控档案。工作目录影响原始 argv、依赖路径文件和命令哈希。相同输出槽中的 ELF 与 Map 可与封存哈希比对。

QEMU 复验用原 phase3.2b-2b 的 decode_release 和相同样本。下方 wrapper 和 SDK 为该实验冻结的工具。只为生命周期测试单独编译 probe。

```bash
TEMPORAL_SDK="$sdk_path" "$retained_cc_wrapper" -O2 -Wall -Wextra -Werror \
  -Wl,--build-id=sha1 h1_real/lifecycle_probe.c -ldl -o "$h1_run/lifecycle_probe"
python3 -B h1_real/verify_qemu.py --retained "$retained_evidence" --baseline "$baseline_run" --work "$h1_run" \
  --harness "$decode_release" --training "$training_collection" --held-out "$cabac_collection" \
  --lifecycle-probe "$h1_run/lifecycle_probe"
cmp evidence/3.3c/oracle-frames.tsv "$h1_run/oracle-frames.tsv"
```

[冻结核验](g0.json) · [三次链接回执](repeatability.json) · [功能回执](qemu-oracle.json) · [生命周期回执](lifecycle.json)
