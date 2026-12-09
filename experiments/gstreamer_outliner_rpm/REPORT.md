# GStreamer 1.24.11 Machine Outliner: independent RPM A/B

**BUILD PASS · OUTLINER_BACKEND PASS · STATIC_ABI PASS · SECURITY PASS · EHABI_FORMAT PASS · EHABI_SEMANTICS UNKNOWN · QEMU_FUNCTIONAL PASS · ARM_RUNTIME NOT_TESTED.** This is an RPi4 Tizen package experiment, not a TV product or real ARM performance result. The same 409-dependency Baseline was reused; no ThinLTO, RELR, Safe ICF, `-Oz` or global toolchain change was mixed in.

## Frozen input and actual execution

The Baseline is the previously successful official `gstreamer-1.24.11-42.src.rpm` GBS build: SRPM SHA-256 `883b66c63534fd4861af215df921c7526ccda669f091c7e3b480259bfb74c16a`, source VCS `platform/upstream/gstreamer#246a202e6f1d71395e39801862b2784c87965c5a`, Base `20261203.022926`, Unified `20261203.094314`. The Candidate cloned that saved source repo and changed only the spec's exported C/C++ flags to add `-moutline`; the complete [spec diff](candidate-spec.diff) is two flag additions. Five other staged source files matched the Baseline byte-for-byte. Actual Clang SHA-256 `a4503090eb8ae65bf9a26778cfb38d962b2ce719c79ed5385a888940835cf92a` and LLD SHA-256 `16ca0f9ba691a4cd96e61bed60b3655dad146293b89a58778b61a6f58bf8309d` matched Baseline. All **409/409** dependency NEVR entries matched.

The isolated GBS build used a private source repo, copied frozen package cache, `--threads=1` and `_smp_mflags -j1`. It completed `1/1` source package and produced **32/32** paired RPMs; the complete successful GBS, process execve and resource logs are retained locally. The first launch stopped **before compilation** because `local/sources` had not been staged in the new root. Its GBS per-package failure log remains local; the outer first-launch log was overwritten during retry and is **not** claimed retained. Staging the same baseline source members with the Candidate spec resolved this local setup error; the successful build did not skip tests or adjust other flags.

Saved actual process argv shows **1,304/1,304** paired Clang compilation commands differed only by one `-moutline` each; no compile output was missing. The Core production `ld.lld` argv was identical. Of 162 paired LLD output names, only two Meson sanity-check argv differed because of random temporary object names; the 160 other paired link argv matched. The Candidate `gstutils.c.o` contains 100 `OUTLINED_FUNCTION_` symbol entries, and the unstripped Core DSO contains 1,261 such entries versus none in the Baseline. This is backend codegen evidence, beyond a spec flag request. See [argv and dependency summary](evidence/identity-summary.json) and [all-argv summary](evidence/all-argv-summary.json).

## Actual size result

All differences are Candidate − Baseline. ELF figures use 157 same-path paired **RPM payload** ELF; PT_LOAD is `p_filesz` sum and is not PSS. The RPMs use the same `xz 5T` payload policy and VCS header.

| Metric | Baseline | Outliner | Difference |
|---|---:|---:|---:|
| 157 ELF bytes | 13,866,904 | 13,579,688 | **−287,216 (−2.071%)** |
| `.text` | 8,248,288 | 7,951,388 | **−296,900 (−3.600%)** |
| PT_LOAD file bytes | 13,639,036 | 13,351,816 | **−287,220 (−2.106%)** |
| `.ARM.exidx` | 175,704 | 185,280 | **+9,576 (+5.450%)** |
| `.ARM.extab` | 9,584 | 9,788 | +204 (+2.129%) |
| `.rodata`, `.data.rel.ro`, `.dynsym`, `.dynstr`, `.rel.dyn` | Same | Same | 0 |
| Main `gstreamer` RPM | 803,392 | 821,412 | **+18,020 (+2.243%)** |
| 13 runtime RPMs | 5,717,864 | 5,843,556 | **+125,692 (+2.198%)** |
| 13 debuginfo RPMs | 12,269,816 | 12,653,384 | +383,568 (+3.126%) |
| All 32 RPMs | 25,145,056 | 25,654,680 | +509,624 (+2.027%) |

ELF counts: 121 smaller, 24 larger, 12 identical. The Core payload DSO is 910,980→898,036 B (−12,944), with `.text` −13,548 B and `.ARM.exidx` +608 B; `libges` has the largest individual ELF decrease, −50,048 B. Main RPM's **uncompressed cpio** stream fell 1,947,192→1,905,752 B (−41,440), exactly its paired ELF byte reduction, while the compressed RPM grew 18,020 B under the same compressor and VCS identity. The package's compression behavior reverses the raw ELF saving. The image compression and installed image footprint were not measured; no RPM/PSS benefit is claimed. Raw paired tables are [ELF CSV](analysis/elf-comparison.csv), [RPM CSV](analysis/rpm-comparison.csv), [summary](analysis/summary.json) and [compression check](analysis/compression.json).

## Compatibility, EHABI and function

All 157 ELF retained the same SONAME, DT_NEEDED, exported and imported symbol multisets, architecture, dynamic tag categories, load permissions, GNU_RELRO/GNU_STACK and relocation type counts. No new W+X load, executable stack or TEXTREL appeared. Three `.gnu.version_r` sections changed bytes because internal version indices reordered; the normalized `(needed DSO, version name, flags)` multiset was unchanged in **157/157**, and each imported symbol's versioned name matched. See [ABI/security](analysis/abi-security.json), [imported-symbol comparison](analysis/abi-versions-deep.json) and [version needs](analysis/version-needs-semantic.json). This is a static ABI pass, not an external consumer or runtime contract proof.

`readelf --unwind` parsed **157/157** Baseline and **157/157** Candidate ELF with no warning or failure. `.ARM.exidx` and `.ARM.extab` grew, and outlined helper calls change control flow; exception unwinding, backtrace accuracy and EHABI handler semantics remain **UNKNOWN** pending targeted ARM execution and component owner review. A private, isolated QEMU ARM smoke ran the same WAV→44.1 kHz mono S16LE pipeline with Candidate RPM payload and target loader/libc. Exit was 0 and output SHA-256 `4f4b7c1ba22a209f2c54b68aaff483955aeea47af96b00c45a156a628573c2e6`, matching the saved Baseline. `gst-inspect-1.0` listed 114 plugins/527 features with the same output hash. Loader trace used `/opt/usr/lib` private payload; both build roots had the same loader/libc SHA-256. QEMU timing is **not** ARM performance evidence; video, hardware plugins and abnormal paths remain NOT_TESTED.

## Build resources and decision

The outer `/usr/bin/time -v` recorded Baseline 45:28.79 wall / 526.51 s user / 264,232 KiB command maximum RSS and Candidate 13:59.67 wall / 434.58 s user / 265,228 KiB command maximum RSS. Baseline suffered known host I/O pressure and Candidate used a warm cache, so **neither wall nor CPU difference is attributable** to Outliner. This outer RSS does not capture a reliable process-tree peak or per-linker RSS. Ninja task durations are retained as diagnostic only. Both builds emitted 316 pre-existing missing-build-id warnings; no added LLD warning was found.

**Decision: NO-GO for size-oriented package-wide enablement at these settings.** Machine Outliner reduced code and ELF bytes, but increased compressed runtime RPMs and EHABI tables. A targeted performance-driven opt-in requires a stable real ARM workload showing a repeatable benefit, acceptable PSS/code residency and call overhead, plus EHABI, plugin, media and security gates. Do not infer runtime gains from QEMU smoke or static code size. Keep the Candidate and full logs for owner inspection; no QuickBuild or device operation occurred.

Raw build root, 32 Candidate RPMs, 157-ELF parser records, actual argv and smoke output remain in the workspace. [SHA-256 manifest](evidence/raw-sha256.json) identifies retained raw files without publishing large binaries or private paths.
