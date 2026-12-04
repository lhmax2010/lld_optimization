# Intranet execution guide

**Acceptance state: PENDING_MANUAL_EXECUTION.** Use the approved GitHub branch and immutable commit SHA for version v1.1.0-arm32-dual-poc.2. [Publication status](PUBLICATION_STATUS.json)

## 1. Obtain the reviewed source

Once the operator supplies all three approved GitHub values, run the following read-only Git operations. Use an empty destination. The expected commit is the full immutable ID supplied by the operator.

```bash
: "${HQ_REPOSITORY_URL:?Set the approved HTTPS GitHub clone URL}"
: "${HQ_BRANCH:?Set the approved branch}"
: "${HQ_COMMIT:?Set the approved full commit SHA}"
git clone --branch "$HQ_BRANCH" -- "$HQ_REPOSITORY_URL" llvm-orderfile-workflow-dual
cd llvm-orderfile-workflow-dual
git fetch origin "$HQ_BRANCH"
git merge-base --is-ancestor "$HQ_COMMIT" FETCH_HEAD
git checkout --detach "$HQ_COMMIT"
test "$(git rev-parse HEAD)" = "$HQ_COMMIT"
sha256sum -c SHA256SUMS
```

Keep Git operations read-only at the remote. Do not push, open a pull request, upload blobs, or send source, logs, measurements or generated artifacts outside the intranet. Store the candidate commit and checksum manifest and all acceptance evidence in the intranet run directory.

## 2. Install and inspect host dependencies

On the validated Ubuntu x86_64 host family, use the local site's approved package source and normal administrative process for standard OS prerequisites.

```bash
sudo apt-get install git python3 time qemu-user-static rpm cpio binutils tar xz-utils curl
```

Install Tizen GBS 2.1.1 and its ARM user-mode integration through the approved intranet Tizen SDK process. Ubuntu's standard packages alone do not provide this GBS setup. Obtain the matching host LLVM 22.1.8 distribution and, if performing device measurement, the authorized Tizen SDK SDB tool. Set these paths for every new shell.

```bash
export LLVM_ROOT=/absolute/path/to/llvm-22.1.8
for tool in git python3 gbs qemu-arm-static rpm rpmspec rpm2cpio readelf cpio tar xz curl; do
  command -v "$tool"
done
test -x /usr/bin/time
gbs --version
python3 --version
qemu-arm-static --version
rpm --version
for tool in ld.lld llvm-profdata llvm-objdump; do
  "$LLVM_ROOT/bin/$tool" --version
done
```

The host tests used Python 3.12. Verify that the installed GBS repositories expose ARMv7l Clang, LLVM/LLD and compiler-rt 22.1.8, and that the site permits creating a new ARM build root. Never substitute a hard-float runtime for this softfp workflow.

## 3. Configure GBS and initialize fresh inputs

Copy `workflow/gbs.conf.example` to an intranet-local configuration file and set its profile, dedicated cache/temp paths, approved immutable repositories and the absolute path to the approved project build configuration in the profile's `buildconf` field. Use unique writable paths, with enough disk space for multiple RPM roots. The launcher sets GBS `-B` independently for every package and profile mode and records each actual command. A local dependency RPM cache is optional. If used, it must contain only approved SDK/system RPMs and a valid `SHA256SUMS`. No previous FFmpeg build root, target ELF, generated Orderfile or Profile is an input to acceptance.

```bash
export RUN_ROOT="$(mktemp -d)"
mkdir -p "$RUN_ROOT/media" "$RUN_ROOT/input"
cp workflow/gbs.conf.example "$RUN_ROOT/gbs.conf"
# Edit the copy to set approved repositories and new local paths.
export GBS_CONF="$RUN_ROOT/gbs.conf"
test -r "$GBS_CONF"
python3 -m zipfile -e third_party/pyelftools/pyelftools-0.32-py3-none-any.whl "$RUN_ROOT/python-deps"
export PYTHONPATH="$RUN_ROOT/python-deps"
python3 -B -c 'import elftools'
cp fixtures/*.h264 "$RUN_ROOT/media/"
fixture_manifest="$PWD/fixtures/SHA256SUMS"
(cd "$RUN_ROOT/media" && sha256sum -c "$fixture_manifest")
```

If approval excludes the bundled clips, replace the two copy/check steps and the fixture manifest assignment with the [local generation recipe](fixtures/GENERATE_LOCALLY.md). Use the resulting media and manifest for the rest of the run. Get the upstream FFmpeg source from the official release location or use the identical upstream tarball from the approved intranet mirror. Check its digest in either case.

```bash
export FFMPEG_SOURCE_TAR="$RUN_ROOT/input/ffmpeg-8.0.1.tar.xz"
curl -fsSL --retry 2 -o "$FFMPEG_SOURCE_TAR" https://ffmpeg.org/releases/ffmpeg-8.0.1.tar.xz
printf '%s  %s\n' 05ee0b03119b45c0bdb4df654b96802e909e0a752f72e4fe3794f487229e5a41 "$FFMPEG_SOURCE_TAR" | sha256sum -c -
```

## 4. Execute the demo and prepare the H.264 baseline

```bash
python3 -B workflow/arm-workflow.py run orderfile-demo --work "$RUN_ROOT/demo" --llvm "$LLVM_ROOT"
lane=experiments/full-comparison/workflow-lane.sh
bash "$lane" n baseline "$RUN_ROOT"
```

The two-TU demo runs its two training cases and an independent holdout. Expected outputs are `19`, `36` and `46 34`. The demo builds its own actual ARM RPMs and records `$RUN_ROOT/demo/results/comparison.json`. The H.264 shared Release contains the GBS-produced uninstrumented baseline and evidence RPM in `base/gbs/ffmpeg-baseline/artifact-rpms/`. Check its `artifacts.json`, `build.log`, `command.sh` and `a/extracted/usr/share/ffmpeg-evidence/link-inputs.tar`. The candidate routes consume the exact same Release object closure.

## 5. Independently generate the two Orderfiles

Run Google-compatible with the shared baseline as its only prior build input.

```bash
bash "$lane" g train "$RUN_ROOT"
bash "$lane" g collect "$RUN_ROOT"
bash "$lane" g generate "$RUN_ROOT"
bash "$lane" g link "$RUN_ROOT"
bash "$lane" g validate "$RUN_ROOT"
```

The expected artifacts are an Entry-instrumented ARM RPM and its evidence under `g/gbs/ffmpeg-training/`, four actual `entry.txt` files and `g-capture/CAPTURE.json`, and `orders-g/g/generation/{native.order,release.order}`. The optimized artifact is `lanes/g/rpms/orderfile-layout-candidate-0.1.0-1.armv7l.rpm`. Verify `verified/g/ADMISSION.json` and its three exact I420 cases. Entry capture must report zero dropped events and demonstrate exact ARM/Thumb site and TU ownership.

Run LLVM-native with the shared baseline as its only prior build input.

```bash
bash "$lane" n train "$RUN_ROOT"
bash "$lane" n collect "$RUN_ROOT"
bash "$lane" n generate "$RUN_ROOT"
bash "$lane" n link "$RUN_ROOT"
bash "$lane" n validate "$RUN_ROOT"
"$LLVM_ROOT/bin/llvm-profdata" show --binary-ids --temporal-profile-traces \
  "$RUN_ROOT/orders-n/profiles/temporal.profdata"
```

Expect a Temporal-instrumented ARM RPM under `n/gbs/ffmpeg-training/`, four actual profraw files and `n-capture/CAPTURE.json`, the verified `orders-n/profiles/{temporal,startup}.profdata`, and `orders-n/n0/generation/{native.order,release.order}`. Inspect the bound DSO Build ID, four traces and unique start marker in the full indexed profile. The exact native Release artifact is `lanes/n0/rpms/orderfile-layout-candidate-0.1.0-1.armv7l.rpm` and its I420, ELF, Map and ARM checks are in `verified/n0/ADMISSION.json`.

The two workflows preserve independent profile semantics and intentionally maintain separate identity sets. Generation addresses complete Training sequences before Release projection. With matching eligible input identities, the reference comparison recorded 320 exact Entry ranks and 313 exact Temporal ranks, with 12 independently proven Temporal Release inline-only exclusions. A fresh independent capture can change sequence or order. Report actual matching, exclusions, hashes and raw profile provenance. Never force a fresh list to match the reference by copying its Orderfile. Unknown or ambiguous identities prevent successful admission.

Optional N1 builds and validates with the same input closure and the already-generated enhancement publication. It remains experimental based on the frozen candidate-selection evidence.

```bash
ORDERFILE_CANDIDATE=n1 bash "$lane" n link "$RUN_ROOT"
ORDERFILE_CANDIDATE=n1 bash "$lane" n validate "$RUN_ROOT"
```

## 6. Validate static and runtime results

```bash
python3 -B benchmark/dual-h264.py static --work "$RUN_ROOT" --output "$RUN_ROOT/dual-static"
python3 -B -m unittest discover -s tests -v
```

The first command creates `dual-static/DUAL_STATIC_COMPARISON.tsv`. Check matching candidate and reference ELF/Map identities, phase-independent exact placement, unchanged ABI and Thumb state, EHABI proof, Thunk metrics, and 90 equal I420 frames per FFmpeg candidate. The unit tests exercise the offline statistics and validation contracts. Historical device results are supplied as [summaries](PERFORMANCE_EVIDENCE_SCOPE.md).

Only run the physical benchmark on an authorized, compatible ARMv7l device, using a dedicated disk-backed executable directory for isolated staging. Use the assigned exact SDB selector and storage path. Set the sample count before staging. The following is the locally tested smoke schedule. It is distinct from the larger frozen evidence datasets.

```bash
: "${SDB_SERIAL:?Set the authorized device selector}"
: "${DEVICE_STORAGE:?Set the authorized isolated staging filesystem}"
sdb devices
bash benchmark/build-harness.sh "$RUN_ROOT/bench-build"
python3 -B benchmark/dual-h264.py prepare --work "$RUN_ROOT" --output "$RUN_ROOT/board" \
  --harness "$RUN_ROOT/bench-build/orderfile-bench-0.1.0-1.armv7l.rpm" --blocks 6
sha256sum "$RUN_ROOT/board/PLAN_LOCK.json"
python3 -B benchmark/dual-h264.py run --output "$RUN_ROOT/board" \
  --serial "$SDB_SERIAL" --storage "$DEVICE_STORAGE" --authorize-isolated-run
```

Expect 54 scheduled rows, balanced across three arms and conditions. Inspect the exact staged identities, native pixel oracle, cache receipts, first successful decode timestamp and separate task exit time in `board/`. Review `RAW.csv`, `ANALYSIS.json`, `MEMORY.json` and `DEVICE_CLEANUP.json`. Record any invalid rows and missing events. Dynamic frequency, thermal state and workload differences may affect results. Do not assert performance equivalence from a confidence interval spanning zero. The smoke schedule tests execution, and its results stay separate from the frozen comparison. If a board is unavailable or unauthorized, record that status and complete the offline tests. To reanalyze a completed new run, use the following command against the directory containing its `RAW.csv`, `MEASUREMENT_LOCK.json` and `ARTIFACT_MANIFEST.json`.

```bash
python3 -B benchmark/dual-h264.py analyze --output "$RUN_ROOT/board"
```

## 7. Handle failed gates

- If GBS reports `have choice for liblldb.so.22.1 needed by llvm: lldb lldb-devel`, pin the matching project build configuration with the approved `Prefer: lldb` setting and isolate its temporary directory. On other missing GBS inputs, identify the exact repository, package, version and architecture using the per-lane build log. Keep the failed output. Correct the approved dependency configuration and start a new lane in a new run directory.
- If the ARM compiler-rt archive is missing, inspect the actual target package and resource-directory resolution. Do not mix compiler targets or calling conventions.
- On invalid profiles, Build ID or identity mismatch, keep the raw files and diagnostic. Recheck the actual RPM, loaded libraries, exact profile origin and the ET_REL/Map/TU evidence. Do not bypass the gate or use a historical list.
- On an ABI, EHABI, link closure, placement or oracle failure, classify that candidate as blocked and preserve the exact failure. Skip device evaluation of that candidate.
- Device failures are retained once. Do not schedule a retry based on result direction. Inspect the cleanup receipt prior to any authorized new run.
- Submit the local intranet acceptance summary to the human operator. Do not push or upload data. Record both workflow statuses and keep newly collected device data separate from the historical summaries.
