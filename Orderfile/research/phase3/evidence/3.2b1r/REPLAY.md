# 3.2b-1R 复验

需要 3.2b-1 的隔离 SDK、原 H.264 构建与 full argv、FATE 样本、校验输出和 launcher。复用原基线阶段生成的实物与令牌，不需要更大的 FFmpeg 构建。 [基线复验入口](../3.2b1/REPLAY.md) · [候选输入和命令](rebuild-receipt.json)

```bash
set -euo pipefail
archive=$(pwd)
export TEMPORAL_BASELINE=/path/to/retained-phase3.2b1
export TEMPORAL_SDK=/path/to/retained-phase3.2a-sdk
export TEMPORAL_WORK=$(mktemp -d)
mkdir -p "$TEMPORAL_WORK/bin" "$TEMPORAL_WORK/collection"
cp -a --reflink=auto "$TEMPORAL_BASELINE/build" "$TEMPORAL_WORK/build"
cp ../3.2b1/bin/cc "$TEMPORAL_WORK/bin/"
for name in AUD_MW_E.264 SVA_BA1_B.264 AUD_MW_E.264.yuv SVA_BA1_B.264.yuv decode_poc; do
  cp "$TEMPORAL_BASELINE/collection/$name" "$TEMPORAL_WORK/collection/"
done
timeout 600 /usr/bin/time -v python3 -B "$archive/rebuild.py"
bash "$archive/collect.sh"
python3 -B "$archive/verify_trace.py" "$TEMPORAL_WORK" "$TEMPORAL_BASELINE" "$archive/../3.2b1"
```

单独复验内部名 hash 时，将本目录的 `hash_probe.c` 放在隔离目录的 `src/libavcodec/hash_probe.c`，用同版 ARM Clang 的 `-S -emit-llvm -O1` 编译此相对路径。比较无开关、`-funique-internal-linkage-names`、再加 `-fdebug-prefix-map=src/=` 或 `-fmacro-prefix-map=src/=` 四种结果。 [实测表](prefix-probe.tsv)

对基线和候选的 `collection/{canonical,startup}.order` 各自按 3.2b-1 的只读 Validator 映射命令生成 `identity.tsv`，然后以如下方式补查实际 Release 对象的输入节、DWARF 和最终地址。传入冻结的 R-A1 ELF、Map 和原始对象锁。 [映射命令入口](../3.2b1/REPLAY.md#release-离线身份复验)

```bash
python3 -B audit_attribution.py --helper ../3.2b1 --validator "$VALIDATOR" \
  --trace-identity "$NAME_REPORT/identity.tsv" --training-elf "$TRAINING_DSO" \
  --release-elf "$RELEASE/result.elf" --release-map "$RELEASE/layout.map" \
  --release-build "$RELEASE_BUILD" --release-lock "$RELEASE_LOCK" --output "$ATTRIBUTION"
```

归档的 @WORK@、@SDK@、@BASELINE@ 分别表示候选目录、只读 SDK 和原训练目录。保留了两份 canonical raw、一份 indexed profile、order 和归因回执。训练 ELF、Release ELF、对象及原始私有路径仅用哈希或原有受控本地输入核验。
