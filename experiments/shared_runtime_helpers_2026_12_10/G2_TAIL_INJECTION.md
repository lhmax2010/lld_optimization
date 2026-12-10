# G2 — libgcc shim tail injection preflight

**Status: BLOCKED; evidence E3 exact-input relink.** The mandatory offline preflight failed for all five selected ELF, including `libgstreamer-1.0.so`. In each case, replaying the original link command reproduced the original ELF SHA-256 exactly. The shim Candidate linked successfully but produced the **same SHA-256 as R0**, not the saved O1 R1. No G2 RPM Candidate was built and no second GBS authentication or build was started.

## Preflight and result

The saved original LLD argv, original objects and 22.1.8 linker, and O1 R1 outputs were reused. For each target, the script located the position of the D6b spec `LDFLAGS` insertion and inserted only `-L/var/tmp/shim` there. The private `libgcc.a` linker script contained `INPUT(AS_NEEDED(-lgcc_s) /usr/lib/gcc/armv7l-tizen-linux-gnueabi/14.2.0/libgcc.a)`. No source or package file was changed. All relinks were serialized inside the same read-only target build root and a private user namespace. The [preflight script](preflight_g2_shim.py) and [five target CSV](g2-shim-preflight.csv) record the method and per-target results; raw linker traces and binaries remain local with hashes in [evidence manifest](g2-evidence-manifest.json).

| Check across five targets | Result |
|---|---:|
| R0 successful and SHA-identical to original | 5/5 |
| Shim link successful | 5/5 |
| Shim script observed in LLD `--trace` | 0/5 |
| Shim ELF SHA-identical to R0 | 5/5 |
| `.text` matches O1 R1 | 0/5 |
| PT_LOAD file bytes match O1 R1 | 0/5 |
| Dynamic import set, including helpers, matches O1 R1 | 0/5 |
| Ordered `DT_NEEDED` matches O1 R1 | 5/5 |

The ordered dependency match is vacuous for this objective: O1 already preserved Baseline order, and the shim output is Baseline. LLD's trace shows the archive under the Clang driver's GCC search directory, followed by the existing `libgcc_s.so.1`; it never shows `/var/tmp/shim/libgcc.a`. In the observed LLD argv, Clang's GCC `-L` directories occur before the package `LDFLAGS` insertion point. Consequently, this proposed spec-only `-L` cannot shadow the earlier archive with the observed search precedence. This is the direct cause of the preflight mismatch.

Per the R4 stop rule, no spec Candidate or diff was created, and there are **no G2 RPM, 157-ELF binding, QEMU output-hash or package-size results**. They are **NOT_TESTED**, rather than assumed equal to D6b. The existing D6b and O1 measurements remain separate research evidence.

## Product-form toolchain conclusion

The saved Clang source places the first `-lgcc` in `clang/lib/Driver/ToolChains/CommonArgs.cpp`, `AddLibgcc` (around line 2435), reached from `AddRunTimeLibs`; `clang/lib/Driver/ToolChains/Gnu.cpp`, `gnutools::Linker::ConstructJob` calls that helper for GNU runtime links (around lines 515 and 545). A guarded Clang driver option that inserts `--push-state --as-needed -lgcc_s --pop-state` immediately before that first `-lgcc` would target the exact position already shown by O1 to preserve `DT_NEEDED` order. It is a small, localized driver change plus option parsing and regression tests, but it still needs static/shared runtime mode guards, architecture and ABI review, and a new controlled package build. **This is a research conclusion, not an approved implementation or tested G2 replacement.** The shim route is stopped.

### PM matrix and HQ edit suggestions

Record G2 as **BLOCKED at five-ELF preflight**: R0 5/5 exact, shim effect 0/5, GBS/RPM NOT_TESTED. Preserve D6b and O1 as prior independent evidence; do not claim their RPM bytes for G2. A Clang driver option can be reviewed as a separate future proposal. No matrix or HQ file was modified.
