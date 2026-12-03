# Phase 3.2b-2b 复验

需要 Phase 3.1 的原始 G0 锁、构建树和 A1/A2 三次回执，以及 E0 原始隔离目录及三次回执。链接脚本重用 E0 的原路径、Orderfile 和原 LLD，确保只更改 CDSort。保留的 ELF、原 Map 及原命令见 SHA256 回执。替换 @E0_RUN@、@E1_RUN@、@RELEASE_EVIDENCE@、@RELEASE_STAGE@ 等标签为已恢复的实际路径。 [G0](g0.json) · [原始产物摘要](repeatability.json)

```bash
set -euo pipefail
export RELEASE_EVIDENCE=/path/to/retained-Orderfile/research/phase3/evidence
export E0_RUN=/path/to/original-E0-run
export E1_RUN=$(mktemp -d)
python3 -B run_e1.py --evidence "$RELEASE_EVIDENCE" --e0 "$E0_RUN" --output "$E1_RUN"
python3 -B audit_e1.py --evidence "$RELEASE_EVIDENCE" --e0 "$E0_RUN" --work "$E1_RUN"
```

逐像素 oracle 只编译小型测试 launcher。与四个 Release DSO 分别运行 100/17/25 帧，实际装载路径、文件摘要与原 I420 oracle 都有回执。 [源码](oracle/decode_release.c) · [装载](oracle/loader-opens.json) · [逐帧核验](oracle/oracle-frames.tsv)

```bash
export TEMPORAL_SDK=/path/to/staged-phase3.2a-ARM-sdk
export TEMPORAL_WORK="$E1_RUN"
export RELEASE_BUILD=$(jq -r .cwd "$RELEASE_EVIDENCE/g0/experiment.json")
export HARNESS_CC="$RELEASE_EVIDENCE/3.2b1/bin/cc"
export ORACLE_DIR="$E1_RUN/oracle"
export TRAINING_COLLECTION=/path/to/frozen-training-inputs-and-yuv
export HELD_OUT_COLLECTION=/path/to/frozen-CABAC-input-framehash-and-aggregate
mkdir -p "$ORACLE_DIR"
cp oracle/decode_release.c "$ORACLE_DIR/"
bash oracle/build_harness.sh
bash oracle/run_oracle.sh
python3 -B oracle/verify_oracle.py --oracle "$ORACLE_DIR" \
  --training "$TRAINING_COLLECTION" --held-out "$HELD_OUT_COLLECTION" --evidence "$RELEASE_EVIDENCE"
```
