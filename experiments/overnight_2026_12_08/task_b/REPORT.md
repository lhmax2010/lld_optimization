# Task B — RE2 ThinLTO local paired RPM

**Status:** local pair PASS; official 20261203.094314 snapshot identity BLOCKED; real ARM performance NOT_TESTED. Date: 2026-12-08.

## Inputs and isolation

Official RE2 `20250812-1` SRPM SHA-256 `1c2703b46c38d288e1eb87218a2e806729503d3373cd5f9d603f179345e56d75`, VCS `platform/upstream/re2#59f54166d1ae3c6ab39d5da8bc9663b897741462`, was reused. Matching Base `20261203.022926` Abseil `20250814.1-1.1` and `-devel` RPMs were fetched using official repomd/primary metadata, verified against repodata checksums, and extracted only to `deps-root`. Their hashes are in `inputs/abseil-metadata.json`. The original read-only GBS root was not modified. Build root: `experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0`; bwrap used user/PID/network isolation and bound only each run's RPM output and `/var/tmp`. `make -j1` for both variants.

The existing root is older than the target snapshot: prior official RE2 dependency comparison found only **14/117** exact NEVR matches; local Clang was `22.1.8-1.6` while the target log used `22.1.8-3.1`. Thus this is a **controlled local paired result**, not a release-equivalent build or a basis for official QuickBuild attribution. Exact-snapshot work needs the QB owner to supply the 20261203.022926 Base plus 20261203.094314 Unified build root or an equivalent pinned dependency closure.

## Build and backend evidence

Both sides use the same source/spec edit, Abseil payload, root, `-Os`, ARMv7-A Thumb-2/NEON/softfp flags, linker and RPM policy. The only A/B switch is `-flto=thin` on RE2 C++ compilation and final link. The common spec edits add an isolated Abseil include/library/pkg-config path and `--thinlto-jobs=1`; `--nodeps` bypasses only the old root's RPM database record, as the exact dependency payload is supplied privately. Diff: `runs/re2_v2/spec-switch.diff`. Both builds retain `-j1`. The retained failed dependency-resolution attempt is in `runs/re2`; the final pair is `runs/re2_v2`. `run_pair.py` reconstructs its private Abseil projection from the pinned, hash-checked RPM inputs; a separate temporary-directory replay extracted 820 entries and found `libabsl_base.so`.

Both final builds exited 0. In `execve.log`, both actually invoke `/usr/bin/ld.lld`; the mounted binary SHA-256 is `9ecd1893b14dd19d8ffb8b582e48c1a4f1019b45019e1851e227c55b9ba57405` and contains `LLD 22.1.8`. Candidate link argv includes `-plugin-opt=thinlto`. All 22 candidate shared-library objects have LLVM bitcode magic `42 43 c0 de`; all 22 baseline objects are ELF. This establishes backend activation, not a performance improvement. No public `.a` is shipped by this spec (`%install` removes `libre2.a`).

| Metric | Baseline | ThinLTO | Delta |
|---|---:|---:|---:|
| `libre2.so.11` bytes | 4,386,656 | 4,148,084 | -238,572 (-5.44%) |
| Main `libre2` RPM bytes | 937,932 | 900,400 | -37,532 (-4.00%) |
| `.text` bytes | 106,284 | 101,732 | -4,552 (-4.28%) |
| PT_LOAD file bytes sum | 197,740 | 189,656 | -8,084 (-4.09%) |
| `.ARM.exidx` bytes | 5,296 | 3,416 | -1,880 |
| `.ARM.extab` bytes | 8,768 | 7,528 | -1,240 |
| Build elapsed, one run | 29.91 s | 28.50 s | -1.41 s, not a stable timing result |
| Sampled process-tree RSS sum peak | 208.0 MB | 202.6 MB | -5.4 MB, sample and shared-page limitations |

Full section table: `analysis/size.csv`; RPM hashes: both `result.json`; raw ELF/ABI: `analysis/elf.json`, `analysis/abi.json`.

## Compatibility and function

SONAME `libre2.so.11`, DT_NEEDED list, architecture, RELRO presence, executable-stack flag, W+X LOAD status, and TEXTREL status match. Both export **82** symbols with the same name/type/binding/visibility. The raw exported-symbol tuple differs only in section index after relink; it is **not** an ABI export mismatch. Neither side has an executable stack, W+X LOAD or TEXTREL according to the ELF reader. `llvm-readelf --unwind` parsed both EHABI tables without error; entries changed as expected from optimization, so this is **format validity**, not proof of every C++ exception path.

A fixed RE2 `FullMatch` consumer built against each private DSO returned `matches=1000` with exit 0 on QEMU ARM. QEMU timings were discarded. Full consumer ABI, exception behavior, and real device throughput remain UNKNOWN. The `.26` device was stopped at Task A preflight because CPU3 was about 95% busy; no device benchmark ran.

**Decision:** keep RE2 as a conditional device pilot candidate. Local size improvement and one functional path are real for this isolated pair. Do not start image QB or claim ARM performance benefit until the official dependency root is matched and the device is idle/stable.
