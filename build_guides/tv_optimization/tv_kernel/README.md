# TV Kernel 6.12.60 multi-candidate build handoff — BLOCKED / UNVALIDATED

The read-only TV product check confirms ARMv7l, 4 KiB pages and a running Linux **6.12.60** vendor kernel. It does **not** provide the complete source commit, frozen `.config`, Kconfig options, build dependencies, actual compiler/linker argv, module inventory or boot image. The private source-revision tag is not a Git SHA and is deliberately omitted from this public Guide. Do not substitute the headed RPi4 kernel source or config.

## Actual input contract

The internal Kernel owner must supply an immutable source checkout/mirror and commit with mapping to the installed kernel RPM; product identity JSON with exact package-entry hash, kernel image/config SHA-256 and source commit; frozen `.config` and vendor build-config hashes in `build_config_files`; dependency lock; exact Clang/LLD/llvm-readelf hashes; complete original build argv; and explicit `vmlinux`/`.ko` paths in `elf_relpaths` plus the compressed boot artifact in `binary_relpaths`. Any produced RPM belongs in `rpm_relpaths`. `prepare.sh` stops if the config hash is not the one bound to the TV product summary. The product owner reviews all boot, module and KMI requirements.

## One shared Baseline, isolated variants

Every Candidate must use the same source, `.config`, modules, security options, target CPU/ISA, toolchain, dependencies and build recipe unless the reviewed single variable necessarily changes the corresponding build flag or Kconfig value. A Kconfig change needs a one-variable patch and an explicit before/after config diff. Do not activate multiple variants together.

| Candidate | Evidence required before build | Stop condition |
|---|---|---|
| `thinlto` | Kernel tree supports its own LTO/ThinLTO Kconfig path; Clang/LLD/llvm-nm/ar identities, bitcode/index/backend proof. | Unsupported tree/toolchain, module/KMI mismatch or boot failure. |
| `dead_code` | Linker script and `KEEP`, initcall, alternatives, jump-table and module symbol reachability audit. | Removed required section or module symbol. |
| `function_sections` | Compiler and linker script support for section granularity; compare with DCE separately. | Script/layout/init or build-resource regression. |
| `outliner` | Actual ARM/Thumb-2 kernel code sequence opportunity and unwind/debug guard. | Exception/unwind, latency or branch cost regression. |
| `size_os_oz` | Original optimization level captured; change to `-Os` or `-Oz` in one named experiment at a time. | Hot-path latency, boot or module size/performance gate fails. |
| `hardware_divide` | Supported CPU feature across every deployed SKU and kernel ISA contract. | Unsupported CPU or changed fault/exception behavior. |
| `codegen` | One identified kernel hot path and one documented LLVM CodeGen flag with target-ISA proof. | No fixed-workload benefit or security/boot regression. |

Kernel dead-section elimination, user-space RELR, DSO/loader settings and C++ WPD are not interchangeable. The runner records ELF section/segment and boot-binary bytes, toolchain hashes, build logs and peak RSS; it does not validate boot, module load, KMI, security, suspend/resume, watchdog or TV workload behavior. No flash/boot action is authorized by this Guide. Run the common `../README.md` sequence only after input admission succeeds.
