# RPi4 Kernel 6.12.80 DCE candidate

Status: **SOURCE/SPEC CHECK PASS; DCE BUILD NOT_TESTED**. The active task is a single-variable DCE candidate for a resource-suitable build machine. No boot, module, functional, performance or size result is claimed. The older Size candidate files are retained only as history and are excluded from the active runner; no `-Oz` work is scheduled.

The input is the checksum-matched Unified `20261203.094314` `rpi4-linux-kernel-6.12.80-0.src.rpm` (SHA-256 `b67cdcac268025c6578ed59a679e204536d05c4a361d89aabc2925e3dacdb7e9`, VCS `platform/kernel/linux-rpi#42aeefac58edeb081aff440f0b60be71cbe49755`). Original `linux-rpi.spec` SHA-256: `bc39a41bdf0def353a4d5ba2ffcb6eb6eb3200b4c665db2638bd26c0a7925812`. Its normal and RT build loops merge the stock config and fragments, then run `olddefconfig`, kernel, DTB and module builds. The frozen normal `.config` has Clang/LLD, `CONFIG_EXPERT=y`, `CONFIG_HAVE_LD_DEAD_CODE_DATA_ELIMINATION=y`, DCE disabled and `CONFIG_CC_OPTIMIZE_FOR_PERFORMANCE=y`.

The active one-line spec diff inserts a supported `scripts/config` call between `merge_config.sh` and `olddefconfig` for **each** normal/RT target:

- `dce.spec.diff`: enable `LD_DEAD_CODE_DATA_ELIMINATION` only.
- `size.spec.diff`: historical, unbuilt and inactive; not generated or accepted by the current runner.

`prepare.py` refuses any original spec whose SHA differs from the pinned SRPM. The current generator produces DCE only; its spec SHA-256 is `bddb0daf4b44823c9c39304c94e0ddf36c7c0b8307354012e5708ad6e073d12e`. No Kernel source, patch list, security setting or module configuration was otherwise changed. The [local preflight](DCE_PREFLIGHT.md) rechecked this exact diff without building a Kernel.

The local pristine-tar import was stopped because its reconstruction required disproportionate CPU/disk resources; no Kernel build was started. A high-capacity machine must first import the exact SRPM, use the Dec 3 matched GBS repositories and the same Clang/LLD binary for Baseline and each Candidate, verify generated `.config` deltas, retain final linker argv and `Module.symvers`, and test boot/modules before application. ARM32 ThinLTO remains blocked by this tree's Kconfig support boundary; it is not a Candidate here.

`build_on_machine.sh baseline|dce` is the active exact-SRPM GBS entry for a resource-suitable machine. It requires `SRPM` and `GBS_CONF`, checks the SRPM/spec hashes and both repository snapshot IDs, confines the import scratch to `WORK` with Bubblewrap, and writes each build log, RPM and resource log under `WORK` (default: this experiment's `local_runs`). Set `JOBS` for the kernel make limit. Run Baseline first, then DCE; check actual generated configs and module ABI before accepting the result. **This script has passed Bash syntax and DCE-only spec preflight, but has not executed a Kernel build.** A machine lacking Bubblewrap or the matched config must stop before import.

After the external build, [analyze_dce_pair.py](analyze_dce_pair.py) can compare explicitly supplied `.config`, `vmlinux`, boot images, `Module.symvers`, modules and RPMs. Its synthetic positive and config-drift negative cases were exercised locally; no actual Kernel artifact was analyzed. `ARTIFACTS_PRECHECK_PASS` is a narrow artifact consistency gate, not KMI or runtime acceptance. The build owner must capture the actual generated `.config` and `vmlinux` from the build root before using it.

Current results: Baseline and DCE Candidate Kernel image/RPM sizes **NOT_TESTED**; linker-script `KEEP`, module ABI, KMI and runtime **NOT_TESTED**. No optimization benefit is inferred from the Kconfig capability alone.
