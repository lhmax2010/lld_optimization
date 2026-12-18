# G-3 inference-engine-tflite dynamic export A/B

The Baseline admission target is the DSO extracted from the selected
snapshot's published RPM. The earlier image validates the consumer screen
and supplies an independent reference.

## Step 1. Source-level consumer closure — PASS

The public Unified Toolchain snapshot `20261214.135307` supplies
`inference-engine-interface-0.5.2-0` VCS `0a2ace955e12` and
`inference-engine-tflite-0.0.9-0` VCS `e59b18b7575b`. Both VCS
identities match the G-2 image record and both SRPM hashes match the
snapshot metadata. [Source URLs and hashes](source-inputs.tsv)

| Lookup name | Source line | G-2 allowlist |
|---|---|---|
| `EngineCommonInit` | `src/inference_engine_common_impl.cpp:304` | Present |
| `EngineCommonDestroy` | `src/inference_engine_common_impl.cpp:457` | Present |

`BindBackend` gets the backend name from the caller or the enumeration
table. An INI controls API framework routing. The selected name is
`libinference-engine-mlapi.so` for MLAPI routing or
`libinference-engine-<backend_name>.so` otherwise. The TFLite route uses
`tflite` in that expression. The interface passes the resulting bare name
to `dlopen(..., RTLD_NOW)` and uses the two fixed literals above. The
object returned by the factory supports the rest of the interface through
virtual calls. There are no computed symbol names in the examined
interface sources. The G-2 image census found zero direct importers and
zero exact filename literals co-occurring with lookup imports. The
constructed filename explains why the interface escapes that literal
screen. No evidence of another named backend API was found within these
source and image inputs.

The backend CMake recipe declares one shared-library target. It has no
executable, test, subdirectory build, existing version script, or explicit
visibility policy in the source/spec files. It links dependency flags
via pkg-config and CMake. The public binary RPM ships the one DSO and
license. The backend source has no `dlsym` or `dlvsym` call. This closes
the package's source-declared in-build consumer set. Actual build argv
will establish the final link scope independently.

[Source scan](source-closure.json) · [Scanner](source_closure.py)

## Step 2. Public snapshot and local dependency freeze — PASS

Unified `tizen-unified-toolchain_20261214.135307` names Base
`tizen-base-toolchain_20261214.053108` in its `build.xml`. The exact
pair was used. The Unified RPM repository's `repomd.xml` supplies the
build configuration. Its uncompressed SHA-256 is
`4f9f17e1e3aa7d97b4018c7925491502882c3c1b767735e7b8bb3df1b9d4d489`.

OBS `createrepomddeps` and `expanddeps` resolved the original spec and
project-wide build inputs from the pair's verified metadata for
armv7l. All 149 selected input RPMs match their public SHA-256, with
126 Base and 23 Unified. Regenerating local metadata with
`createrepo_c` and repeating the solver against Base then Unified
returned precisely the original package names and filenames.
The two source RPMs and one published runtime reference RPM are
retained separately from the build repositories.

The reference contains `/usr/lib/libinference-engine-tflite.so`,
8,244,356 bytes, SHA-256
`dd3e3e693d32b23afb14f40f3acdb88659ddaf2223ddcd31d800c6f8c4da1062`.
The comparison will use the extracted bytes from this RPM. The
build entry uses the frozen repositories and project config.

[Freeze summary](freeze-summary.json) · [149 dependency RPM identities and URLs](frozen-inputs.csv) ·
[Public metadata, source and published reference URLs](metadata-and-reference-urls.tsv) ·
[Freeze script](freeze_repos.py)

## Step 3. Original GBS Baseline — PASS

The first authenticated attempt entered the isolated GBS path and exited
before `%build`. The `--style tar` entry expects the original spec and
tarball pre-exported under the GBS source directory. Its missing export
was reproduced from the original SRPM files with a byte comparison.
The sole environment retry in a fresh root retained the same spec,
snapshot configuration, local dependency repositories, and serial build
settings.

GBS exited 0. The original-spec run produced three RPMs. The extracted
runtime DSO is **byte-for-byte identical** to the selected snapshot RPM
(8,244,356 bytes). The final DSO execve goes through the target Clang
driver and `/usr/bin/ld.lld`, which starts the accelerated LLD executable.
The target packages are Clang and LLVM `22.1.8-1.7.armv7l`.
The [build summary](baseline-summary.json) records the target and
accelerator binary hashes and local logs' SHA-256. Wall time was 1:20.58,
and the recorded peak RSS for the timed build command was 319,472 KiB.

## Step 4. Candidate build and argv audit — PASS

The original tarball is unchanged. The private spec appends the
generated anonymous map and a `target_link_options` rule to the build-local
CMake source before its original `%cmake` invocation. The only target
given the new flags is `inference-engine-tflite`. Both factory names were
already retained by G-2, giving 1,857 map names and no build-time additions.

Candidate GBS exited 0 on its single build. All 149 installed NEVRA,
header digests and payload digests match Baseline. The target and
accelerator Clang/LLD hashes and project configuration match.
The trace has 8 compile argv and 32 auxiliary-link argv on each side,
with identical tokens after normalization of CMake probe temporary names.
The one final DSO link appears at four execve layers (the target driver,
accelerated driver, target LLD, accelerated LLD). At each layer the
only new inputs are `--version-script` and `--undefined-version`, with
the compiler driver forwarding both through `-Xlinker`.
The Candidate additionally invokes a standalone `clang --version`
query. It does not produce an object or ELF. No final link uses a
response file.

[Spec mechanism and map hash](candidate-spec-identity.json) ·
[Build summary](candidate-summary.json) · [Input and argv audit](candidate-audit.json)

## Step 5. Size, ABI and runtime — PARTIAL

All sizes are measured Baseline/Candidate bytes. The RPM row is the
compressed runtime package. The candidate build took 1:30.95 with 319,316
KiB timed-command peak RSS. One build per arm cannot establish a build
performance effect.

| Metric | Baseline B | Candidate B | Delta B | Change |
|---|---:|---:|---:|---:|
| ELF | 8,244,356 | 7,058,952 | −1,185,404 | −14.38% |
| .dynsym | 152,656 | 35,200 | −117,456 | −76.94% |
| .dynstr | 908,254 | 113,907 | −794,347 | −87.46% |
| .gnu.hash | 62,372 | 13,396 | −48,976 | −78.52% |
| .text | 6,303,704 | 6,232,160 | −71,544 | −1.14% |
| .rodata | 277,732 | 277,732 | 0 | 0.00% |
| Runtime RPM | 2,276,292 | 2,085,796 | −190,496 | −8.37% |

**Strict ABI fields PASS.** SONAME, all six ordered DT_NEEDED entries,
version needs, RPM Provides and RPM Requires match. No dependency was
added or removed. Exports drop from 9,195 to 1,857. Every allowlisted
name retains its ELF symbol type, binding and visibility. Both factory
names remain GLOBAL DEFAULT FUNC. The private QEMU loader records 339
of 341 Baseline strong imports and 336 of 338 Candidate strong imports
as resolved. The remaining two per arm are `__aeabi_unwind_cpp_pr0/1`
at `GCC_3.5`. They have no dynamic relocation, and the unchanged direct
dependency `libgcc_s.so.1` exports both at the requested version.
Strong symbol resolution therefore passes 341/341 and 338/338. This
is a provider and loader check, with no exception-unwind workload.

**QEMU 8.2.2 loader and coexistence PASS.** The saved QEMU SHA matches
D-12. The self-written probe uses `RTLD_NOW | RTLD_GLOBAL`, verifies the
factory providers with `dladdr`, calls both factories, and unloads the
handles. Both arms exit zero with identical stdout for backend-only,
backend-first, and filter-first. The frozen build root provides the
loader and primary libraries. The saved image supplies the NNStreamer
TFLite plugin and any dependencies absent in the build root. Both
cross-DSO binding directions remain observable. The recorded bindings
fall from 7,622 to 1,618 for backend-first and from 7,621 to 1,615
for filter-first. These are loader binding records, with repeat records
counted, and coexistence smoke does not establish inference correctness.

**Inference FAIL on both arms.** The probe selected the smallest existing
image Conformer TFLite model. Both backends return `-27066365`
(`INFERENCE_ENGINE_ERROR_INVALID_DATA`) from the loading path, before
inference can produce output. The model's first eight bytes are
`20 00 00 00 54 46 4c 33`. In
`src/inference_engine_tflite.cpp`, `Load` checks for `TFL3` at offsets
0–3. All six existing model files place it at offsets 4–7. The
unchanged check explains the common failure. The original model was
used verbatim.

**Recommendation:** retain the Candidate as a verified size result.
Keep product promotion blocked until the component owner resolves the
model header check and both arms can compare actual inference outputs.
Re-run with both plugin load orders for the inference workload.

[Measured sizes](size-ab.csv) · [ABI, bindings and runtime evidence](validation-summary.json) ·
[Verification script](verify_ab.py) · [Probe and isolated runner](loader_probe.cpp)

## G-3b. Symmetric inference-only experiment

### Step 1. Format evidence and test patch

Original SRPM source `src/inference_engine_tflite.cpp:139`:

```cpp
if (buffer[0] != 'T' || buffer[1] != 'F' || buffer[2] != 'L' || buffer[3] != '3') {
```

In the frozen build root, `flatbuffers/buffer.h:160–164` defines
`GetBufferIdentifier(buf, size_prefixed = false)` by adding
`sizeof(uoffset_t)` for the ordinary buffer. `flatbuffers/base.h:328`
defines `uoffset_t` as `uint32_t`, and line 358 defines a four-byte file
identifier. The ordinary-model identifier therefore occupies offsets
4–7. The TFLite devel header
`tensorflow2/compiler/mlir/lite/schema/schema_generated.h:24935` defines the
model identifier as `TFL3`. The selected original model's prefix is
`20 00 00 00 54 46 4c 33`.

The [test patch](test-only-tfl3-offset.patch) replaces just that
condition, checking the length before reading offsets 4–7.
**仅用于测试，不是本项目的交付。** The original RPM results and
size conclusion remain in G-3.

Patch SHA-256 `622d23744b3e32be45d5b7b34a667bab48dd7222a86b825c6071d0346dd3068b`.

### Step 2. B′ and C′ isolated builds — PASS

B′ and C′ each completed one GBS build from the G-3 frozen repository.
Both builds applied the same SHA-verified patch exactly once. Relative to
their corresponding original specs, both add only the same RPM patch
declaration and application in `%prep`.

The installed identities match 149/149 by NEVRA, RPM header digest and
payload digest. Target and accelerated Clang/LLD hashes match. Eight
compile argv and 32 auxiliary link argv match after normalizing temporary
CMake probe names. Only the single final DSO link receives the map and
`--undefined-version` across the four captured execve layers. There
are no final linker response files. The trace also contains one extra
standalone tool version query on B′, with no build output.

[Patch application proof](g3b-patch-build-proof.json) ·
[Argv audit](g3b-argv-audit.json) ·
[B′ build](g3b-b-prime-build.json) · [C′ build](g3b-c-prime-build.json)

### Step 3. QEMU inference equivalence — PASS

The QEMU 8.2.2 binary, probe binary and unmodified Conformer model match
the hashes in G-3. The probe zeroes every byte of each backend-provided
input tensor and writes the output tensor bytes in name order. On each
side, each scenario ran twice in isolated processes.

| Scenario | B′ calls | C′ calls | B′ repeat | C′ repeat | B′/C′ equality |
|---|---:|---:|---|---|---|
| backend-only | 2/2 | 2/2 | Exact | Exact | Exact |
| backend-first | 2/2 | 2/2 | Exact | Exact | Exact |
| filter-first | 2/2 | 2/2 | Exact | Exact | Exact |

All 12 executions exited zero. The loader traces show the backend in
all executions and the NNStreamer TFLite filter in both coexistence
scenarios. Each execution produced one 20,656-byte tensor. Direct byte
comparison showed identical output across all executions. Its SHA-256
is `0912d02c9e1687b3e319fd645808909ac74575dcdce038ceac67db8a4eafe412`.

This is a functional PASS for the selected model, input and loading
orders on the symmetrically patched pair. The unpatched published RPM
still requires the component owner's model-header fix. The G-3 size
measurements continue to use the original, unpatched G-3 pair.

[Per-trial evidence](g3b-inference-trials.csv) ·
[Inference summary](g3b-inference-summary.json) ·
[Byte comparison script](g3b_inference_results.py)
