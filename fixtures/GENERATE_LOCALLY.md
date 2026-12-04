# Generate synthetic H.264 inputs locally

If distribution of the six bundled clips is declined, generate the inputs on the ClineSR host using an approved host FFmpeg with the lavfi filters and libx264 encoder. This host utility is used to produce data. Target binaries still come from GBS. Use the fresh `RUN_ROOT` set in the [execution guide](../INTRANET_EXECUTION_GUIDE.md). In the input preparation section, substitute the block below for the bundled clip copy and bundled hash check.

```bash
set -eu
: "${RUN_ROOT:?Use the fresh run directory from the execution guide}"
media_dir="$RUN_ROOT/media"
mkdir -p "$media_dir"
ffmpeg -version > "$RUN_ROOT/media-encoder.txt"

encode() {
  name=$1
  input=$2
  frames=$3
  keyint=$4
  min_keyint=$5
  ffmpeg -nostdin -v error -n -filter_threads 1 -f lavfi -i "$input" \
    -frames:v "$frames" -pix_fmt yuv420p -c:v libx264 -threads 1 -preset veryfast -crf 23 \
    -g "$keyint" -keyint_min "$min_keyint" -sc_threshold 0 -f h264 "$media_dir/$name.h264"
}

encode train-a 'testsrc2=size=160x96:rate=24' 24 24 24
encode train-b 'smptebars=size=160x96:rate=24' 18 24 24
encode dev-start 'smptehdbars=size=320x192:rate=24' 48 16 1
encode dev-long 'testsrc2=size=640x384:rate=24,hue=h=30' 192 24 2
encode final-start 'testsrc2=size=320x192:rate=24,hue=h=90' 60 20 2
encode final-long 'testsrc2=size=1280x720:rate=24,hue=h=150' 192 24 2

validate() {
  expected=$2
  actual=$(ffprobe -v error -select_streams v:0 -count_frames \
    -show_entries stream=codec_name,width,height,nb_read_frames -of csv=p=0 "$media_dir/$1.h264")
  test "$actual" = "$expected"
  printf '%s %s\n' "$1.h264" "$actual"
}

validate train-a h264,160,96,24
validate train-b h264,160,96,18
validate dev-start h264,320,192,48
validate dev-long h264,640,384,192
validate final-start h264,320,192,60
validate final-long h264,1280,720,192
(cd "$media_dir" && sha256sum ./*.h264 > SHA256SUMS && sha256sum -c SHA256SUMS)
```

The two training clips matched the bundled hashes on the tested FFmpeg 6.1.1 / x264 core 164 host. The four DEV and FINAL clips are deliberate replacements. The recipe tests their format and frame counts and records actual hashes. Offline QEMU validation with the previously built GBS Baseline, Google-compatible and LLVM-native codecs loaded the expected DSO and produced byte-identical I420 across all 534 frames per arm. A different encoder build can change the bytes of any clip. Keep the generated manifest and the encoder version with the run. Use the same local clips in all arms, apply the normal placement and I420 acceptance gates, and treat performance as a new measurement. The replacement clips do not reproduce the historical benchmark workloads. [FFmpeg filter documentation](https://ffmpeg.org/ffmpeg-filters.html)
