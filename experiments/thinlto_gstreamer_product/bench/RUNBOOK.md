# GStreamer 1.24.11 ThinLTO media pipeline

Status: prepared for ARM device validation; the build host is not performance evidence.

## Fixed input and output oracle

- `pcm_12s_48k_stereo.wav` SHA-256: `96037a8f05c6d1ffc6fe786480e705a08f6352b4eea66a811b22f8bebcbb7178`.
- Run `run_pipeline.sh VARIANT_ROOT INPUT_WAV OUTPUT_DIR` once per fresh process. It invokes the variant's private `gst-launch-1.0` and private plugins: `filesrc ! wavparse ! audioconvert ! audioresample ! audio/x-raw,format=S16LE,rate=44100,channels=1 ! filesink`.
- Require equal output SHA-256, equal sample count and valid caps negotiation on Baseline and ThinLTO. The pipeline exercises Core, libgstbase and media plugins. Add a fixed video decode/convert pipeline only after a licensed, immutable sample and plugin set are frozen.

## Device measurement contract

1. Freeze the ARMv7l image, loader/libc, dependency versions, CPU condition and private A/B payload hashes. No system library replacement. Confirm `LD_DEBUG=libs`, `/proc/$pid/maps` and GStreamer plugin registry show the chosen variant. Warm the private plugin registry separately from timed runs.
2. Use balanced ABBA/BAAB order, independent processes and a bounded pilot. Record every run's wall time, user/system CPU, output hash, exit code, major/minor faults, temperature and frequency. Distinguish warm file cache from unknown cache state. The file sink explicitly uses `sync=false`; no display or audio hardware sink is involved.
3. Sample PSS, code mapping PSS/RSS and Private Dirty in separate runs. Include the full process and individual Core/libgstbase/plugin VMAs; do not sample `smaps` during timing.
4. Loader/ABI, plugin discovery, element negotiation, error handling and published API consumers are separate gates. This one pipeline does not certify all plugins or business functionality. EHABI semantic coverage remains UNKNOWN without an exception path test.

## FFmpeg isolation

Keep all FFmpeg libraries at the same frozen Baseline identity while comparing GStreamer A/B. If testing FFmpeg A/B later, freeze GStreamer to one identity and vary FFmpeg alone. Run FFmpeg's existing AAC encode/decode workload separately; do not interpret a mixed two-variable pipeline as a GStreamer or FFmpeg effect. The prior FFmpeg private RPM pair and fixed input are in `experiments/thinlto_public_perf/` from the workspace root.
