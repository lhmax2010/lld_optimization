# TV-directed LLVM/LLD research on RPi4 Tizen

**Target product:** future TV Tizen LLD adaptation. **Development and validation platform now:** Tizen headed ARMv7l RPi4 Baseline 1247737, Unified `20261203.094314`, Base `20261203.022926`. TV product installation evidence selects representative component families; it is **not** a build or benefit gate for these RPi4 experiments. No TV source, TV Kernel `.config` or internal TV build root is required. Do not report RPi4 results as TV product savings.

## Executable tasks and priority

| Task | Matched RPi4 evidence | Current build gate |
|---|---|---|
| `platform_dali_rpi4/` | `dali3-adaptor` source, 459 dependency NEVRAs, Clang/LLD hashes and controlled Baseline fixed; ThinLTO/Outliner A/B completed, Oz archived | Do not repeat builds or schedule Oz; ThinLTO consumer ABI, Outliner EHABI, function and runtime gates remain |
| `rpi4_kernel/` | linux-rpi SRPM/spec/source, Dec 3 `.config`, `zImage` and `Module.symvers` hashes pinned; ARM32 ThinLTO excluded by Kconfig | Actual source checkout, final argv/toolchain binaries, module/KMI and build root needed |
| `platform_gstreamer/` | 409/409 dependency NEVR matched ThinLTO A/B **already completed** | Do not rebuild it; only new justified single-variable Candidates after ABI review |
| `platform_chromium/` | Source commit and installed RPM version pinned | Actual GN/link argv, response files, toolchain and dependency root needed |
| `platform_coreclr/` | Source commit and installed RPM version pinned | Actual package build commands, dependency root and ABI owner needed |

`rpi4_admission/reference-identity.json` binds this public RPi4 snapshot and selected package versions. The `product_manifest` key in the shared runner is retained for compatibility but points to this **development-platform** identity. The `platform_dali2/`, `tv_kernel/` and `product_admission/` directories are retained only for **future TV integration**; they are not current build prerequisites.

Each current task has a static manifest, an untracked local manifest example, prepare/baseline/candidate/analyze/collect wrappers and a result template. The shared runner checks source commit, platform image, exact package entry, frozen config/spec, dependency lock and Clang/LLD hashes. One Baseline is shared by isolated Candidate source/output trees; Candidate argv may differ only by the declared single-variable tokens or a hash-pinned one-variable patch. Jobs, optional user-scope memory bound, full logs and build resources are recorded. The runner does not synthesize missing package build commands.

```sh
git pull --ff-only origin main
cd build_guides/tv_optimization/platform_dali_rpi4
cp manifest.local.json.example manifest.local.json
# Fill remaining paths, hashes and full argv from the exact RPi4 package build.
export TV_BUILD_ROOT=/approved/isolated/build/root
export TV_BUILD_JOBS=4
./prepare.sh
./build_baseline.sh
./build_candidate.sh '<one reviewed candidate name>'
./analyze.sh '<same candidate name>'
# Only after review of selected evidence:
export TV_EXPORT_APPROVED=1
export TV_EXPORT_ROOT=/approved/local/export
./collect_results.sh '<same candidate name>'
```

`manifest.local.json` is Git-ignored. The selected-evidence collector does not upload; it excludes binaries, source and full logs, and may run only after owner approval. Large artifacts remain on the high-performance machine. Package functionality/ABI/EHABI/security and Kernel boot/module tests remain explicit separate gates. GStreamer historical A/B is reused; RELR/Safe ICF image experiments are not repeated. The shared Guides passed syntax and a tiny host synthetic runner test. A separate controlled GBS workflow has now built the Dali3 Baseline and three independent Candidates; the generic Guide runner itself was not used for those builds. Other large RPi4 Candidates remain unbuilt.
