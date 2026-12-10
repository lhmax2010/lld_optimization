# G1 — GStreamer C `-fno-exceptions` package experiment

**Result: FAIL for adoption; E4 isolated QEMU functional evidence, E3 package and command evidence.** The Candidate builds, but an otherwise identical ARM backtrace probe truncates at its own callback: Baseline 7 frames, Candidate 1 frame. This is a measured unwind regression, so the size reduction does not justify enabling this flag for the package. No device or image was used.

## Controlled build

The frozen GStreamer 1.24.11-42 Baseline was reused. The Candidate used the same source and packaging commit, 409/409 identical dependency names and versions from the build logs, the same isolated GBS entry, `--threads=1` and `_smp_mflags -j1`. The [complete spec diff](spec.diff) adds only `export CFLAGS="$CFLAGS -fno-exceptions"`. The first launch failed before compilation because a saved isolation evidence file had not been copied to scratch; the file was restored, and the one allowed environment retry succeeded. Raw attempt and build logs remain local; their hashes are in [evidence-manifest.json](evidence-manifest.json).

The executed Clang 22.1.8 SHA-256 is `a4503090eb8ae65bf9a26778cfb38d962b2ce719c79ed5385a888940835cf92a`; LLD 22.1.8 is `16ca0f9ba691a4cd96e61bed60b3655dad146293b89a58778b61a6f58bf8309d`. Both equal the saved Baseline identities. The completed `execve` traces establish **1295/1295 C compile argv with exactly one added `-fno-exceptions`, 9/9 C++ compile argv identical, and 159/159 final link argv identical**. There are 157 paired payload ELF and 32 paired RPM. The same 316 missing-build-id warnings appear in each build; there is no new warning class established by this comparison.

## Measured package size

| Metric | Baseline bytes | Candidate bytes | Change | Change % |
|---|---:|---:|---:|---:|
| 157 ELF payload files | 13,866,904 | 13,660,724 | −206,180 | −1.487% |
| `.text` | 8,248,288 | 8,247,956 | −332 | −0.004% |
| `.ARM.exidx` | 175,704 | 4,152 | −171,552 | −97.637% |
| `.ARM.extab` | 9,584 | 1,036 | −8,548 | −89.190% |
| PT_LOAD file bytes | 13,639,036 | 13,437,908 | −201,128 | −1.475% |
| Main compressed RPM | 803,392 | 788,640 | −14,752 | −1.836% |
| 13 runtime RPMs | 5,717,864 | 5,627,216 | −90,648 | −1.585% |
| All 32 RPMs | 25,145,056 | 25,046,196 | −98,860 | −0.393% |
| Main uncompressed cpio | 1,947,192 | 1,912,244 | −34,948 | −1.795% |

`libgstreamer-1.0.so.0.2411.0` alone changed from 910,980 to 891,356 ELF bytes (−19,624); `.text` stayed 550,516 bytes; `.ARM.exidx` changed from 18,576 to 16 bytes and `.ARM.extab` from 864 to 0 bytes. Across all ELF, parsed EHABI entries changed from **21,963 to 519**: CANTUNWIND 1,862→331, inline 19,392→156, extab references 709→32. The [per ELF data](elf-comparison.csv), [RPM data](rpm-comparison.csv), and [summary](summary.json) give the full observations. These are file bytes, not PSS or runtime memory measurements.

## ABI, unwind and function checks

SONAME, normalized exported dynamic symbols and security flags match for 157/157 ELF; all 157 EHABI tables parse. `DT_NEEDED` changes in 152 ELF because `libgcc_s.so.1` is no longer directly needed. Ten RPM `Requires` sets lose their versioned `libgcc_s` requirements. Dynamic imports lose `__aeabi_unwind_cpp_pr0` in 152 ELF, `__aeabi_unwind_cpp_pr1` in 105, and `__gcc_personality_v0`, `_Unwind_Resume` and `abort` in three each. No new import was observed. This dependency and unwind change is a real compatibility surface change even though exported symbols match.

The self-written [probe](backtrace_probe.c) registers a GStreamer debug callback, emits a log through GStreamer, and calls glibc `backtrace()` in that callback. It loads the library from the private variant payload by absolute path and records the actual module sequence. Under the same isolated `qemu-arm` loader and libc, Baseline reported `FRAMES=7` with three internal `libgstreamer-1.0.so.0` frames; Candidate reported `FRAMES=1`, containing only the probe. Both callbacks executed once and exited zero. The probe uses `dlopen`/`dlsym`, rather than a direct `-lgstreamer` link; it still exercises the required internal callback chain. A fixed WAV pipeline produced the same SHA-256 `4f4b7c1ba22a209f2c54b68aaff483955aeea47af96b00c45a156a628573c2e6` on both sides. The plugin inventory also matched exactly: SHA-256 `4420bec91da8ae35b303db3d471930d99ed06051d5c007cb1b820ce24e9d2539`, 114 plugins and 527 features. QEMU gives functional evidence, not ARM timing or product compatibility approval.

The saved source tree has textual `g_autoptr` usage 9 times in 6 files, `g_autofree` 8 times in 1 file, and `g_auto` 12 times in 5 files; see [cleanup-usage.json](cleanup-usage.json). This is a source census, not proof that every site is compiled or run. C++ plugin frames can exist (nine C++ compile commands in this build), and C++ exceptions or `pthread_cancel` crossing C cleanup frames are not validated. Removing exception cleanup support can skip GLib cleanup handlers. The backtrace failure already supplies a direct reason to stop promotion.

## Build resources and decision

The Candidate GBS job exited zero in 11:02 wall time and reported a 264,436 KiB maximum resident set size for the traced controller process. The saved Baseline run recorded 45:28 and 264,232 KiB, but its CPU occupancy was 29% versus 95% for this run; elapsed time is not an attributable build speed comparison, and the process RSS is not whole build peak RSS.

**Stop condition met:** do not promote package wide `-fno-exceptions` on these C sources. A future narrowly scoped experiment would first need an approved unwind/backtrace contract and cleanup semantics, with independent compatibility tests. No new flag combination is authorized in this task.

### PM matrix and HQ edit suggestions

Add G1 as an RPi4 GStreamer research A/B with **package build PASS, static size reduction, unwind compatibility FAIL**. Record the backtrace 7→1 result, 152 `DT_NEEDED` removals, and no PSS claim. Do not list the byte reduction as a deployable optimization. This report makes no direct matrix or HQ changes.
