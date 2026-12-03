# Phase 3.2b-1 复验

以已验收的 ARM LLVM 22.1.8-1.6 SDK 为只读输入。所需工具为 Bash、Python 3.11+、QEMU ARM user-mode、GCC、Make、GNU Binutils、FFmpeg 及 Validator v0。 [SDK 布置](../3.2a/REPLAY.md) · [源与输入锁](g0.json)

## 最小解码构建

设置以下变量。FFMPEG_SOURCE 必须含 G0 的 commit。TEMPORAL_SDK 指向 Phase 3.2a 已准备的目录，内含 sysroot 和 resource。ARCHIVE 指向本目录的绝对路径。

```bash
set -euo pipefail
export TEMPORAL_WORK=$(mktemp -d)
export TEMPORAL_SDK=/path/to/isolated-sdk
ARCHIVE=$(pwd)
FFMPEG_SOURCE=/path/to/frozen-ffmpeg-repository
mkdir -p "$TEMPORAL_WORK"/{src,build,collection,bin}
git -C "$FFMPEG_SOURCE" archive 5fe76358596f66e955f005094e6f34ca525ab23d |
  tar -x -C "$TEMPORAL_WORK/src"
cp "$ARCHIVE/bin/cc" "$TEMPORAL_WORK/bin/"
cp "$ARCHIVE/"{decode_poc.c,g0.json} "$TEMPORAL_WORK/"
cat "$ARCHIVE/phase_markers.c" >> "$TEMPORAL_WORK/src/libavcodec/utils.c"
bash "$ARCHIVE/configure.sh"
(
  cd "$TEMPORAL_WORK/build"
  timeout 600 /usr/bin/time -v make -j3 V=1
)
```

将官方 FATE 的 AUD_MW_E.264、SVA_BA1_B.264 放入 collection，按 G0 核对文件 SHA256。用宿主 FFmpeg 单线程分别生成 framecrc 和 `-pix_fmt yuv420p -f rawvideo` 输出。原实验逐条比对去掉注释的 framecrc 与 FFmpeg 的 `tests/ref/fate/h264-conformance-aud_mw_e`、`h264-conformance-sva_ba1_b`。把 I420 输出写为原文件名加 `.yuv`，并核对 G0 哈希。 [公开 FATE 输入](https://fate-suite.ffmpeg.org/h264-conformance/)

```bash
bash "$ARCHIVE/collect.sh"
python3 -B "$ARCHIVE/profile_metrics.py" \
  "$TEMPORAL_WORK/collection" "$TEMPORAL_WORK/TEMPORAL_PROFILE_METRICS.tsv" \
  "$TEMPORAL_WORK/collection/startup.order"
```

完整输出见隔离目录。归档收录两个 canonical 原始 profile、合并版索引与名单，及其余对照的 hash 和解码 trace。日志用 @WORK@、@SDK@ 代替本机路径。 [实际采集命令](collection.log.txt) · [实际链接 argv](dso-link.jobs.txt) · [指标](../../TEMPORAL_PROFILE_METRICS.tsv)

## Release 离线身份复验

先恢复 G0 所列 Phase 3.1 R-A1 未修改的 ELF、Map、对象及原始锁文件。公开归档对于受控原件保留摘要。使用 SDK 中的 LLVM/ARM 工具可重放 profile 显示与合并。映射不调用 linker。

```bash
VALIDATOR=/path/to/restored-Orderfile/research/phase2/validator
RELEASE=/path/to/frozen-R-A1
RELEASE_BUILD=/path/to/retained-release-object-tree
RELEASE_LOCK=/path/to/original-link-input-lock.json
for scope in canonical startup; do
  python3 -B "$ARCHIVE/map_identity.py" --validator "$VALIDATOR" \
    --train-elf "$TEMPORAL_WORK/build/libavcodec/libavcodec.so.62" \
    --release-elf "$RELEASE/result.elf" --release-map "$RELEASE/layout.map" \
    --release-build "$RELEASE_BUILD" --release-lock "$RELEASE_LOCK" \
    --order "$TEMPORAL_WORK/collection/$scope.order" --out "$TEMPORAL_WORK/map-$scope"
  python3 -B "$ARCHIVE/source_identity.py" --validator "$VALIDATOR" \
    --training-build "$TEMPORAL_WORK/build" --release-build "$RELEASE_BUILD" \
    --release-lock "$RELEASE_LOCK" --release-elf "$RELEASE/result.elf" \
    --release-map "$RELEASE/layout.map" --identity "$TEMPORAL_WORK/map-$scope/identity.tsv" \
    --output "$TEMPORAL_WORK/map-$scope/dwarf-source-joins.tsv"
done
```
