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
