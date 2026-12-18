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
