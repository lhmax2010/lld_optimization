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

## G2r — Clang driver order correction and retry

**Status: BLOCKED at preflight; evidence E3 for the exact R0 replay and driver argv, E2 for the script recursion diagnosis.** This section preserves the original G2 record above. The PM correctly identified its `-L` placement error: in the saved Clang 22.1.8 source, `clang/lib/Driver/ToolChains/Gnu.cpp` adds user `OPT_L` arguments before toolchain library directories. The G2r script reused the saved **Clang driver** final link command, inserted one `-L/var/tmp/shim` after the spec's `-pthread` in `LDFLAGS`, and used `-###` to obtain the actual LLD argv. For `libgstreamer-1.0.so.0.2411.0`, deleting that single `-L` from the generated argv reproduced the saved LLD argv exactly. The user `-L` was argv index **12**, ahead of the first GCC toolchain `-L` at index **13**. The prior G2 inference about search order was therefore wrong.

The revised [preflight script](preflight_g2r_driver.py) first replayed R0 for libgstreamer: exit 0 and SHA-256 exactly matched the original. The shim link then exited **139** before producing an ELF. Its saved LLD stack dump repeatedly alternates `readLinkerScript`, `addLibrary` and `addFile`. The target root's `libgcc_s.so` is itself a linker script containing `GROUP ( libgcc_s.so.1 -lgcc )`; the proposed shim contains `INPUT(AS_NEEDED(-lgcc_s) <real libgcc.a>)`. With the shim directory first, the nested `-lgcc` resolves back to the shim, causing recursive script processing. The generated LLD argv and the recursive stack support that diagnosis. **The failed link did not flush a usable `--trace` file-selection line**, so a direct trace confirmation of the selected archive is UNKNOWN. The first searched `libgcc.a` is `/var/tmp/shim/libgcc.a` by the observed `-L` order; the real archive named by the shim is `/usr/lib/gcc/armv7l-tizen-linux-gnueabi/14.2.0/libgcc.a`.

| G2r gate | Result |
|---|---:|
| Planned preflight ELF | 5 |
| Fully executed before mandatory stop | 1 |
| Clang driver produces only one additional `-L` | 1/1 |
| User `-L` before toolchain GCC `-L` | 1/1 |
| R0 SHA-exact | 1/1 |
| Shim link successful | 0/1; exit 139 |
| `--trace` confirms shim | 0/1; no completed trace |
| `.text`, PT_LOAD, dynamic imports match O1 R1 | NOT_TESTED; no Candidate ELF |
| `DT_NEEDED` order matches Baseline | NOT_TESTED; no Candidate ELF |
| Remaining preflight ELF | 4 NOT_TESTED under stop rule |

The first target failed the five-of-five gate, so the remaining links and GBS build were not run. A second saved Clang `-###` output exposed only shell escaping of `$ORIGIN` in this script's parser; the parser has been corrected, but no second Candidate link was attempted. The [G2r evidence summary](g2r-preflight.json) records the observed argv indices, R0 identity, return code and raw-log hashes. Raw `-###`, LLD stack dump and link outputs remain local.

No G2r spec diff, RPM, 157-ELF result, `DT_NEEDED` 157/157 result, size comparison with D6b, or QEMU smoke result exists; each is **NOT_TESTED**. Rewriting the shim to bypass the nested `-lgcc` would change the approved mechanism and needs a separate decision. No alternate shim or build was attempted. The Clang driver option discussed above remains an independent, unimplemented proposal. No HQ or matrix file was modified.

## G2r2 — absolute shared-runtime shim preflight

**Status: BLOCKED at the literal `--trace` gate; E3 exact-input link and ELF evidence.** The PM-approved shim text is `INPUT(AS_NEEDED(/lib/libgcc_s.so.1) /usr/lib/gcc/armv7l-tizen-linux-gnueabi/14.2.0/libgcc.a)`. Both are absolute paths **inside the saved target build root**. The former is an ARM ELF with SONAME `libgcc_s.so.1`, SHA-256 `09b5d58eec3e8ebc9fe071f67b5e1570fbb4aaa08740e7ee9a3de11da3faa93c`; the latter is the real archive, SHA-256 `da79f0c5f62aee109eb85fbef8a3881fa38a33bd035d63dc176d223bee8c9fda`. This avoids the `libgcc_s.so` script and its nested `-lgcc`. No other shim or option was tried.

The [G2r2 preflight script](preflight_g2r2_driver.py) reused the saved Clang final link command and requested `-###` after adding one spec-style `-L/var/tmp/shim`. For the first target, deleting that `-L` from Clang's generated LLD argv reproduced the saved LLD argv exactly. The shim `-L` was index **12**, preceding the first toolchain GCC `-L` at index **13**. R0 linked successfully with the original SHA. The shim link also succeeded, and its **entire ELF SHA-256 equaled the saved O1 R1**: `3eaaa6254e7eb099573a91c892ddbbc21ee89a2c1cfee5fef4c8a6aa69cb755f`. Consequently `.text`, PT_LOAD file bytes and the complete normalized dynamic import set match O1 R1; ordered `DT_NEEDED` matches Baseline. The LLD `--trace` output lists `/lib/libgcc_s.so.1`, the file named by the shim, but does **not** print `/var/tmp/shim/libgcc.a` itself.

The literal trace requirement is not met. In the saved LLD source, `lld/ELF/Driver.cpp` handles an unknown-magic input through `readLinkerScript()` and returns before constructing an `InputFile` (around lines 247–263). `lld/ELF/InputFiles.cpp` prints `--trace` inside `doParseFile()` for `InputFile` objects (around line 318). Thus this LLD traces the script's resulting ELF inputs, but does not print the linker-script filename. This explains why `shim_read` in the [preflight CSV](g2r2-preflight.csv) is false despite the exact O1 R1 output; it is **not** direct `--trace` evidence of opening the shim. Raw Clang dry-run, LLD trace, outputs and their hashes remain local; selected hashes appear in [evidence JSON](g2r2-evidence.json).

| G2r2 gate | Result |
|---|---:|
| Planned targets | 5 |
| Completed before required stop | 1 |
| Clang one-variable LLD argv; R0 original SHA | 1/1 each |
| Shim link exit 0; full ELF SHA equals O1 R1 | 1/1 each |
| `.text`, PT_LOAD, imports equal O1 R1 | 1/1 each |
| Ordered `DT_NEEDED` equals Baseline | 1/1 |
| LLD `--trace` prints shim script path | 0/1; this LLD does not trace scripts |
| Other preflight targets | 4 NOT_TESTED under stop rule |

The task explicitly requires **5/5 with LLD `--trace` showing shim read** and says to stop if preflight does not pass. Therefore GBS was not started, no authentication was requested, and there is no Candidate RPM or 157-ELF result. `DT_NEEDED` 157/157, D6b RPM size equality and QEMU smoke are **NOT_TESTED**. Accepting exact O1 R1 SHA plus the traced nested ELF, or a file-open trace, as an equivalent shim identity gate would require a revised PM instruction; this task did not substitute a different gate. The earlier G2 and G2r BLOCKED records remain intact. No HQ or matrix file was modified.
