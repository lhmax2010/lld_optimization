# TV Platform and Kernel build handoff (UNVALIDATED on internal machine)

These guides package **fail-closed execution scaffolding**. They do not include company source, credentials, full build roots, private product identity or files. A bounded read-only TV board check confirms the **component families** and Linux 6.12.60, but does not provide a matched source/config/toolchain build contract. The TV image is accessible only on the intranet machine: run [`product_admission/collect_identity.py`](product_admission/README.md) there first, using the owner-provided image/checksum and installed-package manifest. The internal owner then supplies an untracked `manifest.local.json` with the exact product package-entry hash, source checkout, frozen build config/spec, dependency lock, compiler binaries and real build argv. No large build was run by these guides on this workstation.

## Tasks and order

| Task | Why it exists | Current gate |
|---|---|---|
| `platform_dali2/` | Actual TV UI stack installed; older Dali3 evidence is a different component. | Exact private Dali2 source, export/plugin ABI, TV UI workload and toolchain. |
| `tv_kernel/` | TV board reports Linux 6.12.60. | Kernel source+commit, frozen `.config`, boot/module inventory, actual recipe and toolchain. **Build scripts refuse to run until supplied.** |
| `platform_gstreamer/` | Actual TV media stack installed; earlier GStreamer A/B was a different package revision. | TV pipeline, exact private source/config/dependencies and plugin ABI. |
| `platform_chromium/` | Actual TV Web runtime installed; headed-image RELR/ICF coverage gap is historical. | TV GN/final link argv, actual ThinLTO state, reproducible source/deps and web workload. |
| `platform_coreclr/` | Actual TV .NET runtime installed; headed-image CoreCLR/JIT evidence is historical. | TV source/config/dependencies, managed workload and ABI owner. |

Each task has its own README, `manifest.json`, `manifest.local.json.example`, `prepare.sh`, `build_baseline.sh`, `build_candidate.sh`, `analyze.sh`, `collect_results.sh`, and `REPORT_TEMPLATE.md`. `lib/runner.py` is shared. A single Baseline checkout/build output is reused across independently named Candidate variants; every Candidate has a separate checkout/output and an explicit one-variable argv token or patch. The runner records hashes, exact argv, elapsed wall time and `/usr/bin/time -v` resource logs. Failed attempts and full outputs remain under `TV_BUILD_ROOT`; an existing failed result is never overwritten. To resume a successful step, rerun the same script. To retry a failed step, inspect and use a new isolated root.

## Internal machine invocation

```sh
git pull --ff-only origin main
cd build_guides/tv_optimization/platform_dali2
cp manifest.local.json.example manifest.local.json
# Fill only with verified internal paths/hashes and real build argv. Keep this file untracked.
export TV_BUILD_ROOT=/approved/isolated/build/root
export TV_BUILD_JOBS=8
export TV_MEMORY_MAX_MIB=16384   # optional; requires a working systemd --user scope
./prepare.sh
./build_baseline.sh
./build_candidate.sh '<reviewed candidate name>'
./analyze.sh '<reviewed candidate name>'
# After owner review of report/log excerpts only:
export TV_EXPORT_APPROVED=1
export TV_EXPORT_ROOT=/approved/local/export
./collect_results.sh '<reviewed candidate name>'
```

`manifest.local.json` is ignored by Git. Do not place credentials in argv or a checked-in manifest; use the internal approved credential mechanism. `collect_results.sh` produces a **local** selected-evidence archive and never uploads or pushes it. It excludes source, build roots, ELF/RPM files and full logs. The owner reviews its content before authorizing synchronization. Full binary artifacts stay on the internal machine; hashes and `analysis-<candidate>.csv` can be shared only if authorized.

## Boundary and acceptance

- `prepare.sh` rejects missing/mismatched TV product manifest, exact installed-package entry, source commit, frozen build config/spec, clean Git checkout, toolchain hashes, dependency lock or declared Candidate delta. This prevents an old headed source from silently becoming a TV product baseline. Kernel admission also binds the product config SHA-256 to the declared build input.
- Build commands in `manifest.local.json` are owner-provided **argv arrays from the actual package/kernel recipe**, not guesses by this report. `{source_dir}`, `{output_dir}` and `{jobs}` are the only substitutions. Baseline and Candidate argv must be identical after removing the reviewed Candidate-only token list; alternatively use a SHA-pinned one-variable patch with unchanged argv.
- `analyze.sh` compares only explicitly listed ELF/RPM/boot-binary relative paths and records file bytes, `.text`, `.rodata`, `.data.rel.ro`, EHABI, dynamic relocation sections and summed PT_LOAD file bytes for ELF. ABI, C++ exception, kernel boot/module, safety and real TV workload tests remain separate gates; the CSV never asserts PASS for them.
- `TV_MEMORY_MAX_MIB` uses a transient user `systemd-run` scope. If it is unavailable, either run without this optional hard limit under a separately approved resource boundary or stop; the script does not change host services or cgroups.

Local syntax/fail-closed precheck: `python3 -m py_compile lib/runner.py`, `bash -n */*.sh`, and `TV_BUILD_ROOT=/tmp/example ./platform_coreclr/prepare.sh` should return BLOCKED while `manifest.local.json` is absent. These are **not** build validations.
