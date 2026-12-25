# V-0 · Chromium relative-vtable feasibility (offline)

Issued 2026-12-24 by the LLVM/LLD PM. Follows W-1 (`d72ecce`, audit `b2b70e7`).

## Goal

Before anyone spends an intranet Chromium rebuild, find out three things for Tizen ARM32 chromium-efl:
- whether relative vtables can be turned on at all;
- what else must be switched with them;
- how many of W-1's 744 vtable-dominant pages (728 vtable/typeinfo-only pages) would really stop being dirty.

## Inputs (PM verified, 2026-12-24)

| Input | Where |
|---|---|
| Unpacked chromium-efl 1.1.144 source | `/home/linhao/lss/scratch/chromium-w1/source/tar/chromium-efl-1.1.144/` |
| Host (x86-64) copy of the vendor Clang/LLD, same revision `efe9a8c954` | `.../third_party/llvm-build/Release+Asserts/bin/{clang,lld}`. The W-1 probe passed with it. |
| ARM vendor toolchain used by GN | `.../tizen_src/buildtools/llvm-22/bin` |
| Bundled libc++ | `.../buildtools/third_party/libc++` |
| `libchromium-impl.so`, `libv8.so`, `libnode.so`, debuginfo | `/home/linhao/lss/scratch/chromium-w1/` (SHA `a9bfe6fd…` etc. in `*-identity.json`) |
| Per-page classes | `experiments/chromium_w1_2026_12_23/w1-pages.csv`, `w1-dirty-summary.json` |

## Already known (do not redo)

- **Upstream gate.** `build/config/compiler/compiler.gni:157-158`: `use_relative_vtables_abi = is_android && current_cpu == "arm64" && use_custom_libcxx && !is_component_build`. Lines 169-170 assert that it conflicts with `is_cfi`.
- **Tizen choices.**
  - `build/config/c++/c++.gni:17,28`: `use_custom_libcxx = !is_tizen`, so Tizen links the system `libstdc++.so.6`.
  - CFI is off (W-1).
- **The main library imports C++ vtables/typeinfo from outside Chromium**, for example:
  - `_ZTVSo`, `_ZTVSt15basic_streambuf…`, `_ZTVNSt7__cxx1115basic_stringbuf…`, `_ZTVSt12future_error` (GLIBCXX);
  - `_ZTVN10__cxxabiv117__class_type_infoE` and `__si_class_type_info` (CXXABI);
  - `_ZTVN3icu13UnicodeStringE` and `_ZTVN3icu13FieldPositionE` (system ICU).
- **W-1 numbers.**
  - 12,171 symbolic relocations land in vtables.
  - 744 pages are vtable-dominant; 728 contain only vtable/typeinfo targets, 2,981,888 B.
  - Relative vtables would turn vtable slots into 32-bit PC-relative offsets in read-only data, so those slots need no dynamic relocations.

## Steps

1. **Gate and switch set.**
   - List every GN condition that controls `use_relative_vtables_abi`, `use_custom_libcxx` and `use_system_icu` (or the Tizen equivalent) on Tizen ARM32, with file:line.
   - State the minimal GN arg set an intranet trial would need, for example `use_custom_libcxx=true` plus a forced relative-vtable flag plus bundled ICU if required. Say where each would go.
   - Say whether the bundled libc++/libc++abi in this SRPM supports being built with relative vtables for ARM32, with file:line or the build flag.

2. **Compiler probe (host vendor clang, ARM32 target matching Tizen: armv7l, gnueabi, softfp/hardfp as the GN toolchain sets it).**
   - (a) Compile and link a self-contained test program, with classes, virtual calls, a base defined in another TU and a shared library boundary, using `-fexperimental-relative-c++-abi-vtables`.
     - Show the vtable section and relocation types before and after: the dynamic relocation count and where the vtable lands.
     - Run it under `qemu-arm` only if it is already installed and a matching sysroot is available. Otherwise mark the run as NOT_TESTED.
   - (b) Compile one class derived from `std::basic_streambuf<char>` against the Tizen libstdc++ headers, from a read-only libstdc++-devel RPM on download.tizen.org for the same snapshot; record the URL and SHA.
     - Show concretely what breaks: a compile error, a link error, or a silent layout mismatch, for example a virtual call through the libstdc++ vtable layout reading a relative slot.

3. **ABI boundary census for `libchromium-impl.so`** (use debuginfo; `libv8`/`libnode` only if cheap).
   - All imported `_ZTV*`/`_ZTI*`, grouped by provider library: libstdc++/CXXABI, ICU, other. Give the count of each.
   - Chromium classes whose vtables in the ELF have a base class from an external library. Give the count, the pages they sit on, and the top examples.
   - Exported (defined, visible) `_ZTV*`/`_ZTI*` in `.dynsym`. Any user outside chromium-efl would need a rebuild; check the K-1 image census for importers where possible.
   - RTTI: is Chromium built with `-fno-rtti` here? With relative vtables, how do typeinfo objects that point at `__cxxabiv1` vtables behave? Use file:line or the clang docs in the source tree.

4. **Revised bound.** Recompute the dirty-page bound from `w1-pages.csv` for:
   - (A) the whole switch set (custom libc++, bundled ICU if needed): pages freed, upper bound;
   - (B) keeping system libstdc++/ICU, if (B) is possible at all. Otherwise state that it is impossible and why.

   Then list the costs of (A) with numbers where they exist offline:
   - the added libc++ code, if it is linked statically into each of the 15 ELFs or shipped as one DSO;
   - bundled ICU code plus `icudtl.dat` size from the source tree;
   - removal of the `libstdc++.so.6` dependency.

   A cost you cannot measure offline must be marked NOT_TESTED.

5. **Write `v0-REPORT.md`, at most 1.5 pages.** It must give:
   - a verdict: one of "possible as is", "possible only with switch set (A)", or "not possible";
   - the minimal GN arg set;
   - the boundary census table;
   - the revised page bound for (A) and (B) against W-1's 728 pages / 1,452 pages;
   - the cost list;
   - what only an intranet rebuild plus device run can answer.

## Rules

- Follow `pm/CODEX_TOKEN_RULES.md`. The final reply is at most 6 lines.
- Offline only:
  - read-only downloads from download.tizen.org, recording each URL and SHA;
  - no Chromium build, GBS build, QB, device, Gerrit push or upload.
- **The root disk `/` is full.** Put every large file under `/home/linhao/lss/scratch/chromium-v0/`, and reuse `/home/linhao/lss/scratch/chromium-w1/` read-only. Do not write into `/tmp`.
- What to commit:
  - commit only scripts, test-program sources, CSV/JSON summaries and the report, under `experiments/chromium_v0_2026_12_24/v0-*`;
  - never Chromium source or binaries.
- Do not touch:
  - the W-1 files or this task file;
  - Orderfile directories or locks;
  - the HQ report, weekly report, matrix or research summaries.
- Report a FAIL as FAIL.
- One commit, then push.

---

## PM audit — V-0 (`339210b`), 2026-12-24: ACCEPTED, with cost residuals

**Checks against raw data**
- `v0-page-bounds.json`: A gives 728 pages / 2,981,888 B, the same as W-1 (`w1-pages.csv` has 728 pages with `vtable_typeinfo_only=True` and 0 typeinfo-dominant pages). B is `INCOMPATIBLE_GLOBAL_SWITCH`.
- `v0-probe-summary.json`: every stage returns 0 and qemu-arm 5.2 ran.
  - (a) The vtables move from `.data.rel.ro` to `.rodata` and their relocations go to 0 in app and libbase.
  - (b) The `libstreambuf.so` vtable relocations go 15→0, but `R_ARM_JUMP_SLOT` goes **6→20**. A relative slot that points at a function in another DSO needs a PLT stub, and that adds a writable GOT entry.
  - This matters little inside libchromium-impl (hidden visibility, most virtuals local), but it means the bound is not free.
- The main ABI break is shown concretely, not just inferred: `sgetc()` reads `underflow` as `load.relative(vptr, 36)`, while the system libstdc++ slot `0x198520` holds an `R_ARM_ABS32` absolute address.

**Residuals (not blocking)**
- The added bytes for libc++ (static), bundled ICU code and `icudtl.dat` are NOT_TESTED. W-1 did not extract `third_party/icu/common/icudtl.dat`.
- The external-derived class count (1 class, `membuf`, 1 page) is a lower bound: `symbol_level=1` debuginfo has almost no type DIEs.

**PM verdict**
- Relative vtables are **not a linker lever**. They are a C++ runtime ABI switch for the whole Chromium package:
  - custom libc++ (static);
  - bundled ICU plus a data file instead of the system ICU;
  - Node/V8 split disabled or moved to the same ABI.
- Net value is unknown. The gain is at most 2.98 MB Private Dirty per process. Against it:
  - the bundled ICU stops sharing pages with the system ICU that other Tizen processes have mapped;
  - the libc++ copy adds code;
  - PLT/GOT writes appear at DSO edges.
- **Recommendation:** hand it to the Chromium owner as a proposal, with the V-0 evidence and the GN arg set. Do not plan it as LLVM/LLD project work.
- The project's Chromium item stays the single-variable RELR rebuild: one ldflag, −7.28 MB file size, a clean-page and load gain, no ABI change.

**Next for Codex (LLVM/LLD line):** U-1. Attribute the K-1 "unknown linker" ELFs (339 ELFs; 2.91 MB of RELR potential, LWE/tts/openssl3) to fix the true Guarded RELR coverage. Offline.
