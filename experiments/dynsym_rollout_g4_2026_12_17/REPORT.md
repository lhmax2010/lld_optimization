# G-4 nnfw backend dynamic export A/B

Scope is `/usr/lib/nnfw/backend/libbackend_{cpu,ruy,train}.so`. The core
and SDK outputs are controls.

## Step 1. Consumer closure — PASS

The Unified `20261214.135307` source RPM is `nnfw-1.28.0-1`, VCS
`91297fc56cca1d4df16bebe2f92a9e9d2cb6d488`. Its downloaded SHA-256
matches the preserved primary metadata. [SRPM provenance](source-input.tsv)

In `runtime/onert/core/src/compiler/BackendManager.cc:67–68`, the
core passes the bare name `libbackend_` + backend ID + `.so` to
`dlopen` with `RTLD_LAZY | RTLD_LOCAL`. The reference core's RUNPATH
contains `$ORIGIN/nnfw/backend`. The two literal lookups are
`onert_backend_create` at line 80 and `onert_backend_destroy` at
line 91. Both are defined in all three image plugins and mandatory
in each proposed allowlist. The model loader, quantizer and code
generator use other library naming rules and lookups.

The image inventory contains one direct DT_NEEDED consumer of CPU:
`libbackend_train.so`, with 44 same-name imported symbols. Ruy and
train have zero direct consumers. CPU, ruy and train depend on
`libonert_core.so` and have 57, 49 and 39 same-name imports from its
exports, respectively. There is no other direct plugin-to-plugin link
in the inventory. `runtime/onert/backend/train/CMakeLists.txt` declares
the CPU link and the optional train unit test's link against train.
The release spec passes `ENABLE_TEST=OFF`, so that test is disabled.
The built minimal app links `nnfw-dev`; the Android benchmark copies
the CPU DSO but is outside this Tizen recipe. No existing version script
or explicit visibility setting was found in the selected backend target
recipes or the release spec. Baseline execve will provide a separate
check of effective inputs.

[Closure summary](closure.json) · [Image dependency edges](image-link-edges.csv)

## Step 2. Frozen inputs — PASS

The G-3 pair, Unified `20261214.135307` and Base `20261214.053108`,
resolves all 117 nnfw build dependencies from the existing local
cache. The local solver and saved public-metadata solver returned the
same package identities. All 117 local RPM hashes were verified against
the frozen ledger. **Zero additional dependency RPMs** were needed.
One SRPM and four published binary RPMs were downloaded for the source
and admission references. Those references contain seven runtime ELF,
including the minimal application. The unmodified G-3 project config
and isolated GBS entry will be used. Package workers are set to one
and compile jobs are capped at four in both arms.

[Input ledger](build-inputs.csv) · [Reference URLs and SHA](rpm-requests.tsv) ·
[Published ELF identities](freeze-summary.json)

## Step 3. Original Baseline — PASS

The first isolated build of the unmodified SRPM exited 0. All seven
runtime ELF from the four reference packages are byte-identical to
the selected snapshot's published payloads, including the three
backend DSOs, three other runtime DSOs and the minimal application.
Clang/LLD 22.1.8 executed the build. The runtime Clang driver and
target and accelerated LLD binaries match the G-3 tool hashes.
The successful `ld.lld` execve records include one final link for each
backend. [Byte admission](baseline-elf-admission.csv) ·
[Tool and trace identities](baseline-summary.json)

## Step 4. Backend-only Candidate — PASS

The Candidate built successfully on its sole attempt. Only the spec
generates the three anonymous maps and inserts a target-private linker
rule inside each backend's CMake recipe. The CPU map has 186 names
including the 44 train imports, ruy has 49, and train has 98. Each
map retains both factory functions.

All 117 installed package identities and four tool hashes match.
All non-spec packaging files match. The normalized execve audit
matched 798 compile and 56 other link-layer records per arm. For the
three backend final links, the only new inputs are the corresponding
map and `--undefined-version`, forwarded by the driver. All 17 saved
CMake link recipes also match once those additions are removed.
[Map counts and SHA](candidate-map-summary.json) · [Argv audit](candidate-audit.json)

## Step 5. Size, ABI and QEMU — PARTIAL

| Scope | Baseline B | Candidate B | Delta B | Change |
|---|---:|---:|---:|---:|
| CPU ELF | 1,859,620 | 1,230,736 | −628,884 | −33.82% |
| Ruy ELF | 121,580 | 79,256 | −42,324 | −34.81% |
| Train ELF | 1,763,864 | 930,344 | −833,520 | −47.26% |
| Three backend ELF total | 3,745,064 | 2,240,336 | −1,504,728 | −40.18% |
| Runtime RPM | 1,348,948 | 1,241,716 | −107,232 | −7.95% |

Across the three DSOs, `.dynsym` shrank by 76,688 B, `.dynstr` by
1,298,222 B, `.gnu.hash` by 31,756 B, `.text` by 16,020 B and
`.rodata` by 128 B. The three other DSOs and the minimal application
remain byte-identical. The CSV includes every measured section by DSO.

**Strict ABI PASS.** SONAME, ordered DT_NEEDED, version requirements,
RUNPATH, GNU_STACK flags, RELRO and BIND_NOW/TEXTREL indicators match
for all three. The runtime RPM Provides and Requires match, with no
removed dependency. Both lookup names remain GLOBAL DEFAULT FUNC in
each DSO and retained symbol type/binding/visibility is unchanged.
All strong undefined symbols resolve inside each variant's versioned
DT_NEEDED closure. Candidate counts are CPU 197/197, ruy 117/117, and
train 196/196. This is a static provider check. The train component
failure below prevents an execution claim for its backend.

**CPU and ruy QEMU inference PASS.** Both sides were run twice per
backend on the existing single-Conv2D model `mv1.0.tflite` from
`nnpackage/examples/v1.3.0/two_tflites`. The harness wrapped the
unmodified model in a single-model NNPackage manifest because
`nnfw_load_model_from_file` requires a package directory. The first
standalone-file invocation was a harness input error. The manifest
fix did not change the model bytes. The probe passed only the selected
backend ID to `nnfw_set_available_backends`, filled all input buffers
with zero bytes and used QEMU 8.2.2 and the frozen loader. Loader traces
confirm both factory bindings from the requested variant backend. All
eight runs exited zero and emitted the same 1,605,632 output bytes.

**Train step BLOCKED, factory runtime NOT_TESTED.** The existing
`tools/circle_plus_gen/example/sample_tparam.circle` failed on both
arms before the train backend could be reached.
`runtime/onert/api/nnfw/src/nnfw_api_internal.cc:416` calls
`loadTrainingInfo` during package load.
`runtime/onert/core/src/loader/TrainInfoLoader.cc:73–75` explicitly
rejects the sample's `sparse_categorical_crossentropy`. Both runs
returned the same error and produced no loss or tensor output.
Execution stopped on that shared component limitation. No alternate
model or source patch was used.

The size and CPU/ruy results apply to the audited three-link change.
Train runtime promotion remains blocked on a supported training
workload or component-owner resolution.

[Per-DSO sizes](size-ab.csv) · [Static ABI and providers](static-verification.json) ·
[QEMU trials and input hashes](qemu-verification.json)

## G-4b. Non-zero inference and train factory — PASS

The exact G-4 runtime RPMs were re-extracted and checked against the
retained G-4 ELF. The existing `mv1.0.tflite`, NNPackage manifest,
private QEMU 8.2.2 and target loader also match the G-4 hashes.
Only the two test probes were compiled.

The inference probe uses MT19937 seed 20261217 and maps each draw's top
24 bits onto a uniform float32 grid in `[-1, 1)`. The same 602,112
input bytes, with 150,528 nonzero float32 values, reached all eight
runs. Input SHA-256:
`db042aa1e959a1f6e3dded15a823f23c1a561c693daac033b8a5506b20396145`.

| Selected backend | Baseline | Candidate | A/B and repeat byte comparison |
|---|---:|---:|---|
| CPU | 2/2 | 2/2 | Identical |
| Ruy | 2/2 | 2/2 | Identical |

Each run produced 1,605,632 bytes with SHA-256
`185172dcb0249b5c82e7cb6c18e88512a3c0ebdd4f841959813a2fcf50bff26f`.
Both backends differ from the G-4 zero-input output `fa72f470…`.
The CPU and ruy outputs also happen to match each other on this model.
The loader traces confirm both factory bindings from each selected
backend's private DSO.

**Train factory PASS, 4/4.** Each probe first loads
`libonert_core.so`. It then loads the guest path
`/usr/lib/nnfw/backend/libbackend_train.so` with
`RTLD_NOW | RTLD_LOCAL`. The private QEMU prefix supplies this path
from the corresponding G-4 RPM. Both factory addresses resolve to that
DSO and the create and destroy calls each complete once per process.
Every loader trace confirms 44/44 required train-to-CPU bindings.
The training step remains **BLOCKED** for the component limitation
documented in G-4. No training model was changed.

[Trial evidence](g4b-trials.csv) · [Identity and gate summary](g4b-summary.json)
