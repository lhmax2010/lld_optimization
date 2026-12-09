# Actual TV Kernel LLVM build handoff — BLOCKED / UNVALIDATED

The available 1247737 headed RPi4 **rootfs** inventory is not a TV product kernel inventory. It does not provide the actual TV kernel Git commit, `.config`/defconfig, module list, ABI/KMI policy, Clang/LLD identity or build recipe. The fields in `manifest.json` therefore remain null; this Guide will not start a kernel build without owner-attested source, product manifest, dependency lock, exact argv and output list.

Once those are supplied, one Baseline is shared with independent `thinlto`, `dead_code`, `function_sections`, `outliner`, `size_os_oz`, `hardware_divide` and `codegen` Candidates. Only enable variants actually supported by that kernel tree and config. `-ffunction-sections`/GC must respect `__init`, linker scripts, `KEEP`, initcalls, alternatives, modules and symbol reachability. Kernel LTO/ThinLTO requires the tree's supported Kconfig/toolchain path. Hardware divide requires the complete TV SoC/CPU baseline. User-space RELR/DSO/loader mechanisms do not apply to a static kernel image.

Fill `manifest.local.json` with the actual owner-reviewed `make`/build-system argv, source commit and **hash of the frozen `.config`** in the dependency/product evidence. Record `vmlinux`, compressed boot image and representative module outputs explicitly in `elf_relpaths`/`rpm_relpaths` as applicable. This runner only compares ELF/size data; boot, module load, KMI, security, watchdog, suspend/resume, memory and performance remain separate device gates. Do not boot or flash from this Guide without a separate product authorization.

`../README.md` describes the exact execution sequence. Current status: **BLOCKED on actual TV kernel identity and build contract; no kernel optimization result exists in this batch.**
