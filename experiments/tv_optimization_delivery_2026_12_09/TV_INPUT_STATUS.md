# TV Platform / Kernel build-input admission

This public table contains only non-sensitive status. Exact TV build ID, RPM NEVR, internal depot paths, source files and product binaries remain in the owner's approved environment. A bounded read-only board check established installed component families and running Kernel release; it did **not** establish a reproducible compiler/linker build.

| Target | TV installed / running | TV source version mapping | Frozen config and dependency lock | Clang/LLD/final argv | Build Guide |
|---|---|---|---|---|---|
| Dali2 adaptor | Installed; workload mapping UNKNOWN | Installed RPM identity local; immutable checkout **UNKNOWN** | Spec, feature flags, SDK/plugin set **UNKNOWN** | **UNKNOWN** | `platform_dali2/`, BLOCKED until private contract |
| Kernel 6.12.60 | Running release confirmed | Private RPM source-revision tag local; Git mirror commit **UNKNOWN** | `.config`, modules, boot image, KMI **UNKNOWN** | **UNKNOWN** | `tv_kernel/`, BLOCKED until private contract |
| GStreamer | Installed; active pipeline UNKNOWN | Installed RPM identity local; immutable checkout **UNKNOWN** | Meson/spec, plugins, SIMD, dependency lock **UNKNOWN** | **UNKNOWN** | `platform_gstreamer/`, BLOCKED until private contract |
| Chromium | Installed; active Web workload UNKNOWN | Installed RPM identity local; immutable checkout **UNKNOWN** | GN/spec, response files, dependency lock **UNKNOWN** | **UNKNOWN** | `platform_chromium/`, BLOCKED until private contract |
| CoreCLR / JIT | Installed; managed workload UNKNOWN | Installed RPM identity local; immutable checkout **UNKNOWN** | Build flags, archives, dependency lock **UNKNOWN** | **UNKNOWN** | `platform_coreclr/`, BLOCKED until private contract |

The five guides enforce one TV-matched Baseline and independent Candidate directories. Their public manifests retain prior headed-image hashes only under `historical_reference_*`; actual TV source and package hashes belong in untracked private `manifest.local.json`. The product-admission summary must bind the exact installed package line and image checksum before a build. The kernel also requires source/config/boot image identities. A Guide is ready for an owner to fill, **not** proof that the product build is ready or an optimization has passed.
