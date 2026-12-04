# Tizen ARM32 GBS Dual Orderfile Workflow

Technology Preview, version v1.1.0-arm32-dual-poc.2. Generate two Orderfiles independently from FFmpeg 8.0.1 source. The Google-compatible route records real ARM/Thumb function entry offsets and uses Chromium Clustering. The LLVM-native route records real LLVM Temporal profiles and uses LLVM BP. Both routes use the same sealed Release input, GBS packaging, Release validator and device benchmark. The target is ARMv7l Tizen with Thumb-2 and softfp. The H.264 decoder uses the software codec configuration with FFmpeg assembly disabled. This is a Tizen port of the relevant Chromium-style workflow, with no claim of parity with the current native HQ WebEngine workflow.

## Prerequisites and input preparation

Use an x86_64 Linux build host with Tizen GBS 2.1.1, supported ARM user-mode setup, Python 3.12, GNU time, Git, RPM/cpio, GNU readelf, tar, xz, curl and qemu-arm-static. For device timing also install SDB and use an authorized Tizen ARMv7l Raspberry Pi 4 with an executable, disk-backed writable test location. Build repositories must supply matching ARMv7l Clang, LLVM/LLD and compiler-rt 22.1.8, glibc-devel and normal GBS build packages. Host LLVM 22.1.8 must provide llvm-profdata, llvm-objdump and ld.lld. Set GBS to the approved toolchain repository snapshots and pin its project build configuration with the profile's `buildconf` entry. Keep a dedicated temporary directory. `workflow/gbs.conf.example` is a configuration template. GBS may use an optional local dependency RPM cache with a `SHA256SUMS` file. The cache only supplies toolchain and system build dependencies. If repository resolution offers both `lldb` and `lldb-devel` for the required shared library, use the approved matching build configuration that selects the `lldb` runtime provider.

Run these commands from the repository checkout root. Use a fresh run directory. The bundled H.264 media are synthetic test inputs, with no previous objects, profiles or Orderfiles required.

```bash
export GBS_CONF=/absolute/path/to/approved/gbs.conf
export LLVM_ROOT=/absolute/path/to/llvm-22.1.8
export RUN_ROOT="$(mktemp -d)"
mkdir -p "$RUN_ROOT/media" "$RUN_ROOT/input"
python3 -m zipfile -e third_party/pyelftools/pyelftools-0.32-py3-none-any.whl "$RUN_ROOT/python-deps"
export PYTHONPATH="$RUN_ROOT/python-deps"
cp fixtures/*.h264 "$RUN_ROOT/media/"
fixture_manifest="$PWD/fixtures/SHA256SUMS"
(cd "$RUN_ROOT/media" && sha256sum -c "$fixture_manifest")
export FFMPEG_SOURCE_TAR="$RUN_ROOT/input/ffmpeg-8.0.1.tar.xz"
curl -fsSL --retry 2 -o "$FFMPEG_SOURCE_TAR" https://ffmpeg.org/releases/ffmpeg-8.0.1.tar.xz
printf '%s  %s\n' 05ee0b03119b45c0bdb4df654b96802e909e0a752f72e4fe3794f487229e5a41 "$FFMPEG_SOURCE_TAR" | sha256sum -c -
gbs --version
"$LLVM_ROOT/bin/llvm-profdata" --version
```

If the clip bytes are outside the approved distribution, prepare inputs using the [local generation recipe](fixtures/GENERATE_LOCALLY.md) in place of the bundled copy and hash steps.

For an offline run, set `FFMPEG_SOURCE_TAR` to an existing copy of that upstream archive and run the same digest check. Target programs and instrumented DSOs are compiled exclusively through GBS. The launcher checks the source SHA and records tool hashes and the GBS spec. The native Training spec also records the actual compiler-rt archive SHA and Map entry.

## Shared FFmpeg Release baseline

```bash
lane=experiments/full-comparison/workflow-lane.sh
bash "$lane" n baseline "$RUN_ROOT"
```

The lane name here selects the shared baseline command. The uninstrumented RPM and evidence are in `$RUN_ROOT/base/gbs/ffmpeg-baseline/`; `$RUN_ROOT/a/extracted/` is the staging copy. Both workflows replay the same archived object closure. The trained and tested codec is `libavcodec.so.62`. ICF and CDSort are off.

## Google-compatible workflow

This sequence is independent of the LLVM Training and Profile directories. The symbolizer checks the DSO Build ID, load bias, real ARM/Thumb hook return sites, exact ET_REL/Map range and TU. Generation consumes the complete, separate Entry sequences and rejects observations it cannot prove.

```bash
bash "$lane" g train "$RUN_ROOT"
bash "$lane" g collect "$RUN_ROOT"
bash "$lane" g generate "$RUN_ROOT"
bash "$lane" g link "$RUN_ROOT"
bash "$lane" g validate "$RUN_ROOT"
```

- Training RPM and link evidence live under `g/gbs/ffmpeg-training/`.
- Four genuine Entry files and their receipts live under `g-capture/`.
- The native and LLD-ready files are `orders-g/g/generation/native.order` and `orders-g/g/generation/release.order`.
- The optimized **codec-only overlay** RPM is `lanes/g/rpms/orderfile-layout-candidate-0.1.0-1.armv7l.rpm`.
- Exact placement, dynamic ABI, map-relative EHABI, Thumb state, Thunk and functional evidence is in `verified/g/ADMISSION.json`.

## LLVM-native workflow

This sequence is independent of the Entry Training and captures. It records actual profraw files, verifies and merges the complete Temporal sequences, and uses unmodified LLVM BP. The native phase marker remains in each source trace and is removed before Release projection. The full native BP layout is the default performance candidate.

```bash
bash "$lane" n train "$RUN_ROOT"
bash "$lane" n collect "$RUN_ROOT"
bash "$lane" n generate "$RUN_ROOT"
bash "$lane" n link "$RUN_ROOT"
bash "$lane" n validate "$RUN_ROOT"
```

- Training and raw data live under `n/gbs/ffmpeg-training/` and `n-capture/`.
- Verified full and phase indexed files are published as `orders-n/profiles/temporal.profdata` and `orders-n/profiles/startup.profdata`. The publication under `orders-n/n0/generation/` contains `native.order`, `release.order`, the identity audit and the merge receipt.
- The GBS codec-only overlay is `lanes/n0/rpms/orderfile-layout-candidate-0.1.0-1.armv7l.rpm` and its Release receipt is `verified/n0/ADMISSION.json`.

The optional N1 phase-first enhancement can be rebuilt and checked with the same Release inputs. Its static and functional gates pass within this fixture. Its earlier device candidate-selection result did not qualify it as an improvement.

```bash
ORDERFILE_CANDIDATE=n1 bash "$lane" n link "$RUN_ROOT"
ORDERFILE_CANDIDATE=n1 bash "$lane" n validate "$RUN_ROOT"
```

N1 produces its own RPM and receipt under `lanes/n1/` and `verified/n1/`. N2/N3 research evidence is retained separately and the default remains N0.

## GBS demo and independent functional checks

The bundled two-TU demo is a separate Temporal smoke test. It builds an uninstrumented baseline, a real Temporal Training package and both basic ordering variants through GBS. Its outputs verify small positive and holdout cases. The full dual-collector result is the FFmpeg comparison above.

```bash
python3 -B workflow/arm-workflow.py run orderfile-demo --work "$RUN_ROOT/demo" --llvm "$LLVM_ROOT"
python3 -B benchmark/dual-h264.py static --work "$RUN_ROOT" --output "$RUN_ROOT/dual-static"
python3 -B -m unittest discover -s tests -v
```

The FFmpeg validation compares 90 raw I420 frames per candidate, including the independent DEV clip, through QEMU. QEMU is a functional oracle here. The static table `$RUN_ROOT/dual-static/DUAL_STATIC_COMPARISON.tsv` uses each route's exact ranked set and reports its corresponding baseline. In the archived device comparison, the 253-function common DEV evaluation used a separate native Temporal DEV receipt. The staged board oracle validates a different 252 frames per arm.

## Native benchmark and offline comparison

Only start device deployment after local site authorization. Set the exact SDB serial and allowed writable storage path as `SDB_SERIAL` and `DEVICE_STORAGE`. The command stages a temporary isolated copy of the common binary and libraries plus the two codec variants. It checks artifact hashes and decoded pixels, verifies file-specific cache state, and records the first successful decode and process exit from the same pre-fork clock. Keep the board free of unrelated benchmark jobs. The tested six-block command below is a release-candidate smoke run. The archived 135 samples came from a larger independently locked run.

```bash
bash benchmark/build-harness.sh "$RUN_ROOT/bench-build"
python3 -B benchmark/dual-h264.py prepare --work "$RUN_ROOT" --output "$RUN_ROOT/board" \
  --harness "$RUN_ROOT/bench-build/orderfile-bench-0.1.0-1.armv7l.rpm" --blocks 6
sha256sum "$RUN_ROOT/board/PLAN_LOCK.json"
python3 -B benchmark/dual-h264.py run --output "$RUN_ROOT/board" \
  --serial "$SDB_SERIAL" --storage "$DEVICE_STORAGE" --authorize-isolated-run
```

The runner writes `RAW.csv`, `ANALYSIS.json`, exact input and artifact receipts, separate executable RSS/PSS snapshots, oracle and cleanup evidence under `$RUN_ROOT/board/`. Role A is baseline, G is Google-compatible, and O is LLVM N0. Six blocks yield 54 formal rows across three conditions. Choose and record a different positive multiple of six before staging if the test protocol requires more precision. Hardware PMU setup and event availability are independent of application correctness.

Recompute statistics for a completed run without reconnecting the board. The run directory must contain `RAW.csv`, `MEASUREMENT_LOCK.json` and `ARTIFACT_MANIFEST.json`. Analysis writes `ANALYSIS.json` in that directory. See [performance evidence scope](PERFORMANCE_EVIDENCE_SCOPE.md) for the historical comparisons supplied only as summaries.

```bash
python3 -B benchmark/dual-h264.py analyze --output "$RUN_ROOT/board"
```

For manual intranet validation see [the execution guide](INTRANET_EXECUTION_GUIDE.md) and [the ClineSR task](CLINE_SR_TASK.md). Independent intranet acceptance is pending.

See [the concise PoC report](POC_REPORT.md), [the two workflows and benchmark evidence](GOOGLE_VS_OUR_WORKFLOW.md), the [workflow diagram](WORKFLOW_ARCHITECTURE.svg), the [cold benchmark figure](BENCHMARK_COMPARISON.svg), and [release notes](RELEASE_NOTES.md). The [publication checklist](PUBLICATION_CHECKLIST.md) records the two required grants. Portability evidence is recorded in the [EFL feasibility note](EFL_ADAPTATION.md) and the [WebEngine integration plan](WEBENGINE_INTEGRATION_PLAN.md).
