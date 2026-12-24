# W-1 — Chromium/WebEngine offline baseline: RELR + dirty-page sources + LLVM lever states

Goal: for `chromium-efl`, settle with evidence which compiler/linker levers are already on and which are off, and quantify RELR and the dirty-page sources. The result is a proposal the Chromium/WebEngine owner can act on. This round runs no Chromium build; a rebuild needs the intranet machine later.

## What is already known (do not redo)

**12-04 handoff, `experiments/chromium_relr_owner_handoff/REPORT.md`**
- `libchromium-impl.so` has 933,184 `R_ARM_RELATIVE` entries; `.rel.dyn` is 7,568,768 B; there is no RELR.
- G0 Idle measured PSS 21,840 KiB and Private Dirty 5,808 KiB (1,452 pages) in 1 process.
- The handoff listed the reason our Guarded RELR did not apply as UNKNOWN.

**12-23 K-1**
- Chromium's 15 ELFs (157,245,508 B) carry the marker `Linker: LLD 22.0.0 (https://chromium.googlesource.com/a/external/github.com/llvm/llvm-project efe9a8c954…)`. Evidence: `LLD_Image_Check` TARGET-LINKER-EVIDENCE.tsv, matched via the debuginfo `.comment` and the build-id.
- RELR potential: 7,716,964 B across these 15 ELFs.
- Conclusion: Chromium is linked by a vendor LLD, so our LLD patches never run on it.

**PM-verified on 12-23**
- `chromium-efl-1.1.144-1.armv7l.rpm` (Unified 20261214.135307, SHA prefix `483b40d3`) contains `libchromium-impl.so` with SHA `a9bfe6fd…`. This is the same file as in the 12-04 baseline. It has no `.comment` section.
- Build log: `…/tizen-unified-toolchain_20261214.135307/builddata/buildlogs/standard/armv7l/succeeded/chromium-efl.buildlog.txt` (SHA `a50c9845…`).
  - GN args (lines ~1749–1800) include `is_official_build=true use_lld=true use_thin_lto=true lto_level="z" symbol_level=1 exclude_unwind_tables=false enable_mlgo=false`, and set host and target toolchain to `//tizen_src/build/toolchain/tizen:tizen_clang_arm`.
  - The log contains no "relr". The build root contains only system llvm/clang `22.1.8-1.7`, but the spec exports `CC=armv7l-tizen-linux-gnueabi-clang`. Where the vendor LLD 22.0.0 comes from is therefore **unexplained**.
- Debuginfo: `repos/standard/debug/chromium-efl-debuginfo-1.1.144-1.armv7l.rpm` (171 MB).
- Source: SRPM `repos/standard/source/chromium-efl-1.1.144-1.src.rpm` (7.37 GB). The source revision `ddd1009452ea79f932dc850582fdaa3e9980effb` = `accepted/tizen_unified_toolchain`.
- Tizen glibc 2.40 DT_RELR support is already proven: `/home/linhao/lss/LLD_Image_Check/results/2026-11-25-phase3b-relr-final/REPORT.md`, which has the loader check plus a QEMU load. Cite it; do not redo it.

**Disk:** `/` is 100% full (1.4 GB free), and `/opt/nvme-home` and `/tmp` are on it. Put all large files under `/home/linhao/lss/scratch/chromium-w1/` (260 GB free). Stream the SRPM, extract only the needed paths, delete the SRPM afterwards, and keep its SHA.

## Steps

1. **Toolchain identity.**
   - From the spec and source, find where the clang/ld.lld that GN's `tizen_clang_arm` invokes comes from:
     - a prebuilt in the tarball (path, version, revision `efe9a8c954`);
     - built in `%build`;
     - or the system 22.1.8.

     Give `file:line` and explain the 22.0.0 marker.
   - State whether the system clang 22.1.8 compiles or links any of the 15 ELFs.

2. **RELR feasibility.**
   - Find the GN arg or ldflags that control RELR (e.g. `use_relr_relocations`, `--pack-dyn-relocs=relr`, `-z pack-relative-relocs`) and why they are off for Tizen (`file:line`).
   - Show whether that vendor LLD supports `-z pack-relative-relocs`, from its version/source or by running it if it is in the tarball and runnable.
   - Cite the glibc 2.40 evidence above.
   - Give exact RELR bytes for `libchromium-impl.so`, `libv8.so` and `libnode.so` (reuse K-1 for the other 12).
   - Propose the minimal change (one GN arg or ldflag line, with location). Do not apply it.

3. **Dirty-page sources** (`libchromium-impl.so`, plus `libv8.so` if cheap). Symbols come from the debuginfo RPM; check the build-id/debuglink match first.
   - List every page in writable or RELRO PT_LOADs that receives a dynamic relocation.
   - Classify each relocation target by its containing symbol: vtable `_ZTV*`, typeinfo `_ZTI*`/`_ZTS*`, other function-pointer tables, string-pointer arrays, other data, no symbol. Split `R_ARM_RELATIVE` from symbolic relocations.
   - Report pages per dominant class and the total relocated pages, compared with G0 (1,452 pages / 5,808 KiB).
   - Upper bound for relative vtables (`-fexperimental-relative-c++-abi-vtables`): count the pages whose relocations are only vtable or typeinfo.

4. **Lever state table.** For each lever, give current state with `file:line`, the static bytes in `libchromium-impl.so` where computable, and the expected effect:
   - ICF (`--icf=all` or safe?);
   - ThinLTO and its level;
   - RELR;
   - relative vtables;
   - unwind tables (`exclude_unwind_tables=false`; `.ARM.exidx`/`.extab` bytes);
   - symbol visibility / `.dynsym` size;
   - `--gc-sections`;
   - CFI or other hardening that affects size;
   - `-Bsymbolic` / `-z now`;
   - `use_custom_libcxx`.

5. **Write `w1-REPORT.md`** (≤ 1.5 pages): the toolchain identity, RELR proposal with bytes, the dirty-page table, the lever table, what needs a Chromium rebuild (intranet machine) and what needs a device. Do not edit the 12-04 handoff files.

## Rules

Follow `pm/CODEX_TOKEN_RULES.md`.

- Offline only. Use read-only downloads from download.tizen.org and record URL + SHA.
- No Chromium or GBS build, no QB, no device, no Gerrit push, no uploads.
- Large files only under `/home/linhao/lss/scratch/chromium-w1/`. Do not write large files to `/`, `/tmp` or `/opt/nvme-home`.
- Commit only scripts, CSV/JSON summaries and the report, to `experiments/chromium_w1_2026_12_23/w1-*`. Do not commit source or binaries.
- Do not touch Orderfile directories or locks. Do not edit HQ reports, weekly reports, matrices or research summaries.
- Report a FAIL as FAIL.
- One commit, push to research main. Final report ≤ 6 lines.

## Report back

- Where the 22.0.0 linker comes from (`file:line`).
- RELR: the controlling switch and why it is off; vendor LLD support yes/no; bytes for the three main ELFs.
- Relocated pages vs G0 1,452, with the share per class and the vtable-only page bound.
- The 3 most promising off-levers, with bytes.
- Commit SHA.

---

## PM audit — W-1 (`d72ecce`), 2026-12-24: ACCEPTED

**Checks against raw data**
- `w1-relr.csv`: the potential bytes over 15 ELFs sum to **7,716,964 B**, the same as K-1. The SHA of libchromium-impl is `a9bfe6fd…`, the same as the frozen 12-04/12-14 ELF.
- `w1-impl-static.json` relocation counts: `R_ARM_RELATIVE` (23) has 933,184 entries, matching the RELATIVE lane total in `w1-dirty-summary.json`. The symbolic types 2/17/18/21/22 total 16,622 entries, matching the symbolic lane. Adding 121 TLS entries gives 949,927 writes, matching the report.
- `w1-pages.csv` has 1,452 rows. The dominant classes sum to 744+24+169+387+128 = 1,452, and 728 pages have `vtable_typeinfo_only=True`.
- `w1-linker-probe.json` is PASS. The x86-64 host copy at `llvmorg-22-init-14273` reports `efe9a8c954`, and a minimal ARM link with `-z pack-relative-relocs` gives `DT_RELR`/`RELRENT=4`.
- Source check: `build/config/compiler/BUILD.gn:1230-1237` (`thinlto_optimize_default`) sets `--lto-O0` for every target. `tizen_src` never switches to `thinlto_optimize_max`, so the ThinLTO link step does **no IR optimization**. The opt level used at compile time is separate.

**PM interpretation (important for planning)**
- **RELR does not reduce Private Dirty.** The writable LOADs of libchromium-impl have 1,266 RELRO pages plus 191 file-backed RW pages, 1,457 in total. 1,452 of them receive relocation writes. G0's 1,452 dirty pages are therefore "every relocated page", almost by construction. RELR keeps the same writes. Its gains are:
  - a smaller file (−7.28 MB `.rel.dyn`);
  - fewer clean pages of `.rel.dyn` read at load, which saves clean PSS shared by all Chromium processes;
  - less relocation work at load.
- **The real Private Dirty lever is fewer relocated pointers.**
  - Relative vtables have an upper bound of 728 pages = 2.98 MB per process. They need full C++ ABI closure and the vendor clang.
  - "Other data" (387 pages) and string-pointer arrays (169 pages) are only reachable by source changes or by `-fPIC` data layout. That is not a linker lever.
- Residuals, not blocking:
  - the SHA of the ARM-side `tizen_src/buildtools/llvm-22` binaries was not checked;
  - WPD and `--lto-O0` size effects are NOT_TESTED.

**Next.** Everything left needs an intranet Chromium rebuild (the user decides):
- (R) a single-variable RELR build: one ldflag at `tizen_src/ewk/efl_integration/BUILD.gn:222-226`;
- (V) relative vtables, a full rebuild with ABI closure;
- then a device PSS/Private Dirty check of both against G0.

No further offline Chromium work is planned.
