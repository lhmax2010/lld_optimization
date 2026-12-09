# RPi4 6.12.80 Kernel DCE: run on the internal build machine

**Guide status: READY FOR INTERNAL EXECUTION; actual Kernel A/B NOT_TESTED.** This guide is for the RPi4 Tizen development Kernel, not the TV product Kernel. It uses the existing [exact-SRPM GBS runner](../../experiments/rpi4_kernel_dce_size/build_on_machine.sh) and its DCE-only spec change. It does not request `-Oz`, ThinLTO, a device connection, flashing or a QuickBuild.

## 1. Freeze the internal inputs

On the internal machine, pull the research repository and set these **local** paths. The source checkout is an identity cross-check; the runner itself imports the pinned SRPM so that its build input is byte-identical to the admitted RPi4 source package. Keep the source checkout and all large artifacts on the internal machine.

```bash
git pull --ff-only origin main
export RESEARCH_REPO="$PWD"
export KERNEL_REPO=/absolute/path/to/existing/kernel-rpi
export SRPM=/absolute/path/to/rpi4-linux-kernel-6.12.80-0.src.rpm
export GBS_CONF=/absolute/path/to/matched/gbs.conf
export WORK=/absolute/path/to/private/kernel-dce-work
export JOBS=4   # Choose from the machine's CPU and RAM budget.

git -C "$KERNEL_REPO" rev-parse HEAD
sha256sum "$KERNEL_REPO/packaging/linux-rpi.spec" "$SRPM"
rpm -qp --qf '%{VCS}\n' "$SRPM"
rg -n '20261203\.022926|20261203\.094314' "$GBS_CONF"
```

Required RPi4 identities: source VCS `42aeefac58edeb081aff440f0b60be71cbe49755`; SRPM SHA-256 `b67cdcac268025c6578ed59a679e204536d05c4a361d89aabc2925e3dacdb7e9`; original spec SHA-256 `bc39a41bdf0def353a4d5ba2ffcb6eb6eb3200b4c665db2638bd26c0a7925812`; Base snapshot `20261203.022926`; Unified snapshot `20261203.094314`. The existing checkout need not be changed. If it is at a different commit or has a different spec, **do not substitute it** for this RPi4 A/B input; use the exact SRPM or stop and record the mismatch. The runner checks the SRPM, spec and repository snapshot markers again. It has not been run on this internal machine.

Use the site's already approved GBS execution permissions. The import uses an isolated workspace and Bubblewrap; do not modify host security settings to make it run. Choose `WORK` on a volume with room for two retained builds, build roots, logs and RPMs. `JOBS` affects kernel make parallelism; the GBS package scheduler remains `--threads=1`.

## 2. Build and preserve Baseline before reusing the root

```bash
bash "$RESEARCH_REPO/experiments/rpi4_kernel_dce_size/build_on_machine.sh" baseline
```

Check `"$WORK/result-baseline/build.log"` for the complete GBS success marker and actual Clang/LLD link commands. Record `sha256sum` for the **executed** Clang and `ld.lld` binaries found in this build root, not only RPM versions. Save the installed dependency NEVR list from the GBS log or its build-root RPM database. Confirm the generated normal and RT `.config` files still have DCE disabled and unchanged security/module options.

**Before running Candidate**, locate the exact normal target `make O=` object tree from this build's log. The spec builds with `O=build/${target}` under its source tree. A bounded locator is:

```bash
BUILDROOT="$WORK/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0"
rg --files --hidden "$BUILDROOT/home/abuild/rpmbuild/BUILD" \
  -g 'vmlinux' -g '.config' -g 'Module.symvers' -g 'zImage'
```

Set `BASE_OBJECT_TREE` to the directory containing the normal target's `.config`, `vmlinux` and `Module.symvers`; set `BASE_BOOT_IMAGE` to its corresponding `zImage`. Do not select an RT, compressed-stage or stale file by name alone. Capture before the shared GBS root is reused:

```bash
export BASE_OBJECT_TREE=/absolute/path/to/normal/make-O-directory
export BASE_BOOT_IMAGE=/absolute/path/to/its/zImage
python3 "$RESEARCH_REPO/build_guides/rpi4_kernel_dce_61280/collect_actual.py" \
  --object-tree "$BASE_OBJECT_TREE" --boot-image "$BASE_BOOT_IMAGE" \
  --output "$WORK/result-baseline/normal-artifacts"
```

The collector refuses missing/symlinked inputs, requires ARM ELF32 `vmlinux`, copies the four named outputs and all `.ko` files under that **explicit** object tree, and records hashes. Keep original build logs and `result-baseline/RPMS`. If `vmlinux` or modules were removed by GBS cleanup, stop; do not compare a different build's files. Repeat the capture for the RT target separately if it is part of the release contract.

## 3. Build the single-variable DCE Candidate

```bash
bash "$RESEARCH_REPO/experiments/rpi4_kernel_dce_size/build_on_machine.sh" dce
```

The runner clones only its isolated imported source and adds the one-line spec change enabling `CONFIG_LD_DEAD_CODE_DATA_ELIMINATION` after `merge_config.sh` and before `olddefconfig`. It does not select a Size or ThinLTO candidate. Confirm both generated normal and RT `.config` files retained the DCE value; if Kconfig silently disables it, the experiment is **FAIL/BLOCKED**, not a zero-gain result. Capture the normal target before any further build:

```bash
export DCE_OBJECT_TREE=/absolute/path/to/dce/normal/make-O-directory
export DCE_BOOT_IMAGE=/absolute/path/to/its/zImage
python3 "$RESEARCH_REPO/build_guides/rpi4_kernel_dce_61280/collect_actual.py" \
  --object-tree "$DCE_OBJECT_TREE" --boot-image "$DCE_BOOT_IMAGE" \
  --output "$WORK/result-dce/normal-artifacts"
```

Record actual final `ld.lld` argv, linker scripts, executed tool hashes, dependency NEVR and `/usr/bin/time -v` resources for **both** builds. The runner retains the full GBS logs and RPM hashes, but it does not automatically collect `vmlinux` or its linker response files.

## 4. Compare and gate the result

```bash
B="$WORK/result-baseline/normal-artifacts"
C="$WORK/result-dce/normal-artifacts"
python3 "$RESEARCH_REPO/experiments/rpi4_kernel_dce_size/analyze_dce_pair.py" \
  --baseline-config "$B/.config" --dce-config "$C/.config" \
  --baseline-vmlinux "$B/vmlinux" --dce-vmlinux "$C/vmlinux" \
  --baseline-boot "$B/boot" --dce-boot "$C/boot" \
  --baseline-symvers "$B/Module.symvers" --dce-symvers "$C/Module.symvers" \
  --baseline-modules "$B/modules" --dce-modules "$C/modules" \
  --baseline-rpms "$WORK/result-baseline/RPMS" \
  --dce-rpms "$WORK/result-dce/RPMS" \
  --output "$WORK/dce-normal-comparison.json"
```

The analyzer compares `vmlinux`, `.text`, `.rodata`, boot image, RPM/module sizes, config changes and `Module.symvers`. `ARTIFACTS_PRECHECK_PASS` is only a narrow static consistency result. Separately inspect the real ARM linker script and generic `KEEP`/initcall rules in `arch/arm/kernel/vmlinux.lds.S` and `include/asm-generic/vmlinux.lds.h`; compare required section and exported-symbol retention, module load contracts and KMI. A removed required symbol, unexpected config/ABI change, linker warning, boot or functional regression stops promotion. Only an authorized later device test can establish boot and runtime safety.

## 5. Report and sync

Keep source, `.config`, full logs, RPMs, `vmlinux`, boot image, modules, response files and exact internal paths on the internal machine. Publish only approved, sanitized counts, SHA-256 identities, diffs and selected non-sensitive log excerpts. Mark build, artifact, KMI, boot, security and performance gates separately; **do not report a size saving until both actual builds and their identities are verified**. Do not push this internal output automatically or include credentials in a public report.
