# Dali3 adaptor ARMv7l multi-optimization experiment

## Baseline: PASS

The first actual GBS Baseline build completed on 2026-12-09. Input is the official `dali3-adaptor-3.0.0-1.src.rpm` from Unified `20261203.094314`, with Base `20261203.022926`. Its source tar and spec were exported unchanged from the imported SRPM; source tar SHA-256 `e86e150d20c69bdf0a261ef66b8c9eda7f6028189cfca269c90deceb1ce0dec1`, spec SHA-256 `0e90dc833e28318f9fb65e142c4df23208d894c7bd7c0e87816f57a6821a30c3`. The source RPM VCS header is `platform/core/uifw/dali-adaptor#d83b5df23341f62d9860d1fd5eff81c8a8f592d9`. The local imported Git commit in the rebuilt RPM header is an import artifact, not a change to source contents.

The build used `gbs build -A armv7l -P tizen_unified_standard --spec dali-adaptor.spec --threads=1 --define 'jobs 2' --define '_smp_mflags -j2' --fail-fast` and the snapshot repositories above. GBS installed 459 dependency NEVRAs. The spec ran `make -j2`. The full private build log, dependency lock, tool invocation trace, RPMs, and resource log are retained in this experiment's local workspace directory.

Actual build traces show `/emul//usr/bin/clang-22` compiling and `/usr/bin/ld.lld` linking ARM ELF32. The compiler SHA-256 is `a4503090eb8ae65bf9a26778cfb38d962b2ce719c79ed5385a888940835cf92a`; the ARM LLD SHA-256 is `393980111aab7ab071b65c2671b755cd25b3206602612a3fc9c98a4039a62b98`. Installed `llvm` and `clang` RPM metadata identify version `22.1.8-3.1` and VCS `2c661e1c3976c8108987e05049af5cafd665a18d`. The Baseline has no ThinLTO, visibility, outliner or Oz experiment option.

| Baseline artifact | Result |
|---|---:|
| Main RPM bytes | 911,608 |
| Main RPM SHA-256 | `3e32c3d26ecd13fcf9562cce0e22bb658c8558840bc51e1e7960d14be0a1ce05` |
| `libdali3-adaptor.so.3.0.0` bytes | 2,205,408 |
| Library SHA-256 | `3bffba121349b409b0d4dea40714540ffa7b77c77eb44a200d9e2d00cb497d61` |
| `.text` bytes | 1,223,776 |
| `.rodata` bytes | 268,437 |
| `.ARM.exidx` bytes | 66,800 |
| `.rel.dyn` bytes | 50,248 |
| GBS elapsed time | 629 seconds in build log; 10:52.47 outer wall time |
| Outer command maximum RSS | 345,792 KiB (not aggregate concurrent build peak) |

The core library is ELF32 ARM and has four PT_LOAD segments and PT_GNU_RELRO. This is a build reproducibility result, not a size or runtime optimization claim. Baseline functional testing and direct loaded-content comparison with the published snapshot binary remain pending.

The saved headed Baseline 1247737 ELF inventory records the same source VCS, path, RPM version, ELF byte count, `.text`, `.rodata`, `.dynsym`, `.dynstr`, `.rel.dyn` and `.ARM.exidx` sizes for this library. Its SHA-256 (`9fb50cf96709762b66e3e9c20ad5040be604323ea062b69ca3d24d60f74a5351`) differs from the rebuilt hash above. The inventory does not prove byte-identical PT_LOAD contents or explain the difference; this rebuilt Baseline is suitable for controlled same-root A/B only after Candidate dependency and toolchain identities are checked.

## Independent Candidates

Four source-level spec differences were prepared: ThinLTO, default visibility, Machine Outliner, and C++ `-Oz`. Actual Baseline argv inspection then showed **454/454 Dali3 project compiles already have `-fvisibility=hidden`**, so the proposed visibility Candidate is redundant and is stopped before build (see [precheck](VISIBILITY_PRECHECK.md)). The other three remain independent Candidates. **Current full-RPM Candidate builds: BLOCKED at a fresh system authentication dialog; no Candidate compilation began.** Two pending authentication attempts were ended without touching the completed Baseline. The prepared single-authentication sequential runner and all local inputs are retained for retry. Independent real C++ object replays with `-moutline` and `-Oz` compiled successfully; see [Outliner](OBJECT_OUTLINER_REPORT.md) and [Oz](OBJECT_OZ_REPORT.md). Full ABI, EHABI, security, function and runtime checks are required before any application recommendation. Large binaries and full build logs remain local and are not uploaded to GitHub.
