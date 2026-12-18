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
