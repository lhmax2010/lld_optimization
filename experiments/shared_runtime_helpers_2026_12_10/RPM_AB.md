# D6b — GStreamer shared runtime helper RPM A/B

**Status: BUILD PASS; single variable PASS; static ABI PASS within the stated scope; QEMU smoke PASS.** This is a research build, not a product or performance approval. The Baseline is the saved GStreamer 1.24.11-42 Clang/LLD GBS build; only the Candidate was built in this task.

## Inputs and build identity

The Baseline and Candidate used the same GStreamer 1.24.11 source archive, three distribution patch files and manifest. Their five non-spec staged source files have identical SHA-256 values; see [source identity](d6b-source-identity.json). The sole spec change is the one-line [complete diff](d6b-candidate-spec.diff): append `-Wl,--push-state,--as-needed,-lgcc_s,--pop-state` to the existing `LDFLAGS` after `-pthread`. No CFLAGS, CXXFLAGS, Meson option or packaging rule changed.

The GBS build succeeded with `--threads=1`, `_smp_mflags -j1`, and the existing isolation entry. All **409/409** dependency NEVRs matched the Baseline (canonical sorted list SHA-256 `9a40b4361e219d871642d94b76100e44264652dc51f742bd198e0d36b2620a58`). Actual executed accelerator binaries were Clang 22.1.8-3.1 SHA-256 `a4503090eb8ae65bf9a26778cfb38d962b2ce719c79ed5385a888940835cf92a` and LLD 22.1.8-3.1 SHA-256 `16ca0f9ba691a4cd96e61bed60b3655dad146293b89a58778b61a6f58bf8309d`, identical to the earlier Baseline evidence. The target loader and libc hashes were `d7039e125c02fc92c2432474ff50c9f5eb487be08bda8013035677b8803bfe63` and `c81b7a9460550c3715e6ffdfd490b1afdb43fa7a4a12244fd1c9833c00d9fe97`.

The complete build log and `execve` trace remain in the local isolated experiment directory; their hashes and the 32 Candidate RPM hashes are in [evidence manifest](d6b-evidence-manifest.json). No password was recorded. This public report contains only summary evidence.

## Single-variable gate

The [argv audit](d6b-argv-audit.json) compared actual successful `execve` calls, rather than spec text alone:

| Check | Result |
|---|---:|
| Paired `subprojects/` Clang compile commands | 1304/1304 exact argv matches |
| Paired LLD link commands | 159/159 have exactly one insertion of `--push-state --as-needed -lgcc_s --pop-state` |
| New group before driver-added first `-lgcc` | 159/159 |
| RPM payload link targets covered | 157/157 |

All 157 Candidate ELF matched the D6 independent R1 relink for `.text`, PT_LOAD file bytes and dynamic helper-import count. This cross-check establishes that the RPM build reproduced the planned link effect. The five other source inputs and the 409 dependency identities also matched. The original Baseline build was not repeated.

## Measured size

All RPM rows are **compressed RPM file bytes**. The ELF row counts real RPM payload files, including stripping, and therefore differs from D6's unstripped relink file-byte total.

| Metric | Baseline | Candidate | Delta | Change |
|---|---:|---:|---:|---:|
| 157 payload ELF bytes | 13,866,904 | 13,745,088 | −121,816 | −0.878% |
| 157 `.text` bytes | 8,248,288 | 8,110,704 | −137,584 | −1.668% |
| 157 PT_LOAD file bytes | 13,639,036 | 13,517,208 | −121,828 | −0.893% |
| Main RPM | 803,392 | 801,308 | −2,084 | −0.259% |
| 13 runtime RPMs, including main | 5,717,864 | 5,700,308 | −17,556 | −0.307% |
| 13 debuginfo RPMs | 12,269,816 | 12,197,616 | −72,200 | −0.588% |
| All 32 RPMs | 25,145,056 | 25,055,204 | −89,852 | −0.357% |
| Main RPM uncompressed cpio stream | 1,947,192 | 1,938,000 | −9,192 | −0.472% |

`.rel.plt` grew from 224,240 to 226,208 B (+1,968 B) because shared helper calls require PLT relocations. `.ARM.exidx` changed from 175,704 to 175,680 B (−24 B). Per-file values and hashes are in [ELF CSV](d6b-elf-comparison.csv) and [RPM CSV](d6b-rpm-comparison.csv); computed totals are in [summary JSON](d6b-summary.json). RPM compression, debug data and packaging metadata mean the RPM delta is smaller than `.text` savings. These are static bytes, not PSS or boot-time measurements.

The D4 image-wide static helper upper bound is 735,400 B across a different set of 2,837 ELF. It must not be added to this component result or presented as an image saving.

## ABI, EHABI and security

Exported dynamic symbols and SONAME match for **157/157** ELF. Every ELF retains the same `DT_NEEDED` **set** and no ELF newly gains `libgcc_s.so.1`; RPM `Requires` sets match for all **32/32** packages. `DT_NEEDED` **order** changed in all 157 ELF, with `libgcc_s.so.1` moved before other dependencies. This is a real loader search-order change and needs target-runtime review if adopted beyond research. The saved D6 R1 relink shows the same helper binding: helper imports rise from **278 to 632** (+354); the only non-helper import change is removal of `raise@GLIBC_2.4` in **108** ELF. There are no other non-helper import additions/removals. The PM reviewed this specific change: `raise` came from the statically linked libgcc division-by-zero handler and the shared handler provides the corresponding behavior. The versioned `libgcc_s` ABI imports observed in the set are `GCC_3.0`, `GCC_3.3.1` and `GCC_3.5` on both sides; the new helper binding increases the use of that existing runtime dependency.

For all 157 ELF, GNU_RELRO, executable stack, W+X PT_LOAD, TEXTREL, dynamic security flags and segment permission/alignment signatures matched. `readelf --unwind` parsed all Candidate ELF. This confirms EHABI table format, **not** exception-handler semantic equivalence. Zero-division behavior, plugin-dependent symbol resolution and full ARM business paths remain **NOT_TESTED**.

## Functional smoke and resources

An isolated QEMU ARM run with the saved target loader/libc used the same fixed 12-second WAV input (SHA-256 `96037a8f05c6d1ffc6fe786480e705a08f6352b4eea66a811b22f8bebcbb7178`) and WAV parse → audio conversion → resample → 44.1 kHz mono S16LE pipeline. Candidate exit was 0 and output SHA-256 `4f4b7c1ba22a209f2c54b68aaff483955aeea47af96b00c45a156a628573c2e6`, identical to the saved Baseline. `gst-inspect-1.0` exited 0 and listed 114 plugins/527 features; listing SHA-256 `4420bec91da8ae35b303db3d471930d99ed06051d5c007cb1b820ce24e9d2539` also matched. QEMU validates this functional path only; no ARM performance, PSS, startup, unusual input or complete exception behavior was measured.

The Candidate GBS process took 16:48.51 wall time, 535.44 s user CPU, 237.15 s system CPU and 263,572 KiB `time -v` maximum RSS. The saved Baseline took 45:28.79 wall time, 526.51 s user CPU, 274.30 s system CPU and 264,232 KiB reported maximum RSS. The RSS figure is not an aggregate process-tree peak. Build caches and host I/O differed; **these are resource records, not a controlled build-speed result**. Both logs contain 561 warning lines, including 316 missing-build-id warnings. Build exit status was 0 and one package build succeeded.

## Conclusion and review suggestions

**Research outcome: static size PASS; product promotion BLOCKED.** The single link option produced a small but reproducible RPM/ELF reduction with matching exports, dependency sets and isolated smoke output. Runtime PLT overhead, dynamic-loader ordering effects, real ARM performance/PSS and exceptional division paths remain unmeasured. Keep this Candidate as a research artifact; use an isolated target ARM validation and owner ABI review before proposing package-level deployment. Do not infer a whole-image benefit from this result.

Suggested matrix/HQ edits for the PM to review later: add a component-level shared-libgcc-helper row with `.text` −137,584 B, 157 ELF −121,816 B and 13 runtime RPMs −17,556 B; label it **RPi4 GStreamer research A/B**, not TV or image-level gain; record the `DT_NEEDED` order and PLT-call runtime gates. No matrix or HQ file was modified in this task.
