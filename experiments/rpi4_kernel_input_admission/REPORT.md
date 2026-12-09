# RPi4 6.12.80 Kernel input admission — source/config/package PASS, build pending

The RPi4 headed Baseline 1247737 Unified source manifest pins `platform/kernel/linux-rpi` to `42aeefac58edeb081aff440f0b60be71cbe49755`; its observed running release was `6.12.80-arm-rpi4-v7l`. This is the **RPi4 development Kernel**, not the TV product Kernel.

The [official Unified `20261203.094314` package repository](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261203.094314/repos/standard/packages/) Primary metadata has SHA-256 `891b5f908fb6e5cc431a0e8ba4e345e769257a17ac6f96062bf819cbc3ec0b76`. Its ARMv7l `arm-rpi4-linux-kernel-devel` RPM SHA-256 is `aa67e344395739e8320eb585d9b59ac331df22b3450521b465695ba523298498`; its matching boot RPM SHA-256 is `06f9d3513fc419bbddca3b765e3f411588125a60ff192950d622c4fa795f4141`. Both downloaded files matched repository checksums, and RPM VCS headers matched the saved source commit.

Selected extracted members, without installing RPMs:

| Input | SHA-256 / observation |
|---|---|
| Frozen `.config` | `688e66c3d0c2e31c09fb563d9905420475319787c4d6764cd7b7e210a4f6d33c` |
| `zImage` | `22a69529b673c0e67098c1f55f39a322ff362a06d6d325d2f0cc1bb8734b5596` |
| `Module.symvers` | `fd1bf28f859933424c88f0e65c224bf4992c18e78cd0c5d0e59b1f72e8beb28c` |
| `kernel.release` | `6.12.80-arm-rpi4-v7l` |
| Compiler metadata | Clang 22.1.8, LLD 22.1.8; actual binary hashes/final argv remain unverified. |

The config has `CONFIG_CC_IS_CLANG=y`, `CONFIG_LD_IS_LLD=y`, `CONFIG_LTO_NONE=y`, `CONFIG_HAVE_LD_DEAD_CODE_DATA_ELIMINATION=y`, `# CONFIG_LD_DEAD_CODE_DATA_ELIMINATION is not set`, `CONFIG_CC_OPTIMIZE_FOR_PERFORMANCE=y`, `CONFIG_MODULES=y` and `CONFIG_MODVERSIONS=y`. `CONFIG_THUMB2_KERNEL` is unset. The exact same `.config` SHA appears in an older local RPi4 SDK, but this report's provenance is the independently verified **Dec 3** RPM; it does not assume the older snapshot is otherwise identical. The package hash and source commit match the intended snapshot, while boot-file hash was not directly compared with a running device in this task.

Status: RPI4_SOURCE=PASS; CONFIG/BOOT_PACKAGE=PASS; TOOLCHAIN_VERSION_METADATA=PASS; ACTUAL_TOOLCHAIN_BINARY/FINAL_ARGV=UNKNOWN; KERNEL_THINLTO_KCONFIG_SUPPORT=UNKNOWN; BASELINE_BUILD=NOT_TESTED; CANDIDATE_BUILD=NOT_TESTED; BOOT/MODULE/FUNCTION/SECURITY=NOT_TESTED. The next build step must use the exact source/config and module/KMI contract; ThinLTO is allowed only if this ARM32 Kernel tree supports it. No Kernel was compiled, installed or booted here. Raw RPMs and extracted files stay in the local workspace; only hashes and analysis are published.
