# TV Platform and Kernel build handoff (UNVALIDATED on internal machine)

These guides package **reviewed input identities and fail-closed execution scaffolding**. They do not include company source, credentials, full build roots, or private product files. A generic headed RPi4 image is not proof of a TV SKU. The TV image is accessible only on the intranet machine: run [`product_admission/collect_identity.py`](product_admission/README.md) there first, using the owner-provided image/checksum and installed-package manifest. The internal owner then supplies `manifest.local.json` for each task and the resulting product identity, source checkout, dependency lock, compiler binaries and exact build argv. No large build was run by these guides on this workstation.

## Tasks and order

| Task | Why it exists | Current gate |
|---|---|---|
| `platform_coreclr/` | Exact headed-image G0 mapping and RELR/ICF effects; C++ runtime/JIT and public archive contract. | TV product installation, exact build recipe, dependencies, managed workload and ABI owner. |
| `platform_gstreamer/` | Already completed GStreamer 1.24.11 ThinLTO A/B; a reusable multi-candidate package environment for later **separate** variables. | TV media pipeline use and internal machine environment; do not repeat existing A/B without a reason. |
| `platform_chromium/` | Largest measured mapping; previous image RELR/ICF coverage gap; GN requested ThinLTO but actual backend unknown. | TV product use, GN/final link argv, reproducible source/deps and workload. No assumed native→ThinLTO test. |
| `tv_kernel/` | Actual TV kernel version/config/toolchain are absent from this workspace. | Product kernel source+commit, exact `.config`/defconfig, boot/module inventory and owner command. **Build scripts refuse to run until supplied.** |

Each task has its own README, `manifest.json`, `manifest.local.json.example`, `prepare.sh`, `build_baseline.sh`, `build_candidate.sh`, `analyze.sh`, `collect_results.sh`, and `REPORT_TEMPLATE.md`. `lib/runner.py` is shared. A single Baseline checkout/build output is reused across independently named Candidate variants; every Candidate has a separate checkout/output and an explicit one-variable argv token or patch. The runner records hashes, exact argv, elapsed wall time and `/usr/bin/time -v` resource logs. Failed attempts and full outputs remain under `TV_BUILD_ROOT`; an existing failed result is never overwritten. To resume a successful step, rerun the same script. To retry a failed step, inspect and use a new isolated root.

## Internal machine invocation

```sh
git pull --ff-only origin main
cd build_guides/tv_optimization/platform_coreclr
cp manifest.local.json.example manifest.local.json
# Fill only with verified internal paths/hashes and real build argv. Keep this file untracked.
export TV_BUILD_ROOT=/approved/isolated/build/root
export TV_BUILD_JOBS=8
export TV_MEMORY_MAX_MIB=16384   # optional; requires a working systemd --user scope
./prepare.sh
./build_baseline.sh
./build_candidate.sh thinlto
./analyze.sh thinlto
# After owner review of report/log excerpts only:
export TV_EXPORT_APPROVED=1
export TV_EXPORT_ROOT=/approved/local/export
./collect_results.sh thinlto
```

`manifest.local.json` is ignored by Git. Do not place credentials in argv or a checked-in manifest; use the internal approved credential mechanism. `collect_results.sh` produces a **local** selected-evidence archive and never uploads or pushes it. It excludes source, build roots, ELF/RPM files and full logs. The owner reviews its content before authorizing synchronization. Full binary artifacts stay on the internal machine; hashes and `analysis-<candidate>.csv` can be shared only if authorized.

## Boundary and acceptance

- `prepare.sh` rejects missing/mismatched TV product manifest, source commit, clean Git checkout, toolchain hashes, dependency lock or declared Candidate delta. This prevents a generic headed image from silently becoming a TV product baseline.
- Build commands in `manifest.local.json` are owner-provided **argv arrays from the actual package/kernel recipe**, not guesses by this report. `{source_dir}`, `{output_dir}` and `{jobs}` are the only substitutions. Baseline and Candidate argv must be identical after removing the reviewed Candidate-only token list; alternatively use a SHA-pinned one-variable patch with unchanged argv.
- `analyze.sh` compares only explicitly listed ELF/RPM relative paths and records file bytes, `.text`, `.rodata`, `.data.rel.ro`, EHABI, dynamic relocation sections and summed PT_LOAD file bytes. ABI, C++ exception, kernel boot/module, safety and real TV workload tests remain separate gates; the CSV never asserts PASS for them.
- `TV_MEMORY_MAX_MIB` uses a transient user `systemd-run` scope. If it is unavailable, either run without this optional hard limit under a separately approved resource boundary or stop; the script does not change host services or cgroups.

Local syntax/fail-closed precheck: `python3 -m py_compile lib/runner.py`, `bash -n */*.sh`, and `TV_BUILD_ROOT=/tmp/example ./platform_coreclr/prepare.sh` should return BLOCKED while `manifest.local.json` is absent. These are **not** build validations.
