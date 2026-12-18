# 2026-12-18 same-day batch (one LLVM/LLD Codex session, sequential, no GBS package build)

User decision 12-18: I-1 (ICF v2 dali3-adaptor package build) needs two large builds and
cannot finish today; it moves to next week, except its read-only step 0, which runs here.
Run T1 → T2 → T3 in order in the existing LLVM/LLD session; commit + push after each.
Nothing here builds a GBS package or touches a device.

## T1 — duplicate static TFLite: read-only check

Facts: `libinference-engine-tflite.so` (8,244,356 B) and
`/usr/lib/nnstreamer/filters/libnnstreamer_filter_tensorflow2-lite.so` (8,243,264 B) each
embed TensorFlow Lite (`.text` ≈ 6.30 MB each). 12-11 census: 438,088 B byte-identical
function bodies, ≤ 2.02 MB more that differ only by addresses. G-9 notes the filter uses
`tensorflow2-lite-devel`.

1. For both DSOs, from the G-3 and G-9 Baseline build records (captured argv/response files;
   no rebuild): which TFLite archive or library is linked (path, providing RPM, NEVR, VCS,
   SHA), and the TFLite-related compile/link flags.
2. If the build trees are still on disk, relink each once with the captured argv plus
   `-Wl,--why-extract=<file>` (output discarded) to list the archive members pulled in;
   otherwise derive members from symbol names. Compute: members common to both, their
   `.text`/`.rodata` bytes in each DSO, and members unique to each.
3. Does any RPM in Unified `20261214.135307` / Base `20261214.053108` ship a shared TFLite
   library (file name, size, SONAME, exported TFLite symbols)? Is it in the image already,
   and who uses it?
4. Net estimate for "both link one shared TFLite library": bytes removed from the two DSOs
   minus the shared library bytes that would have to be added (0 if already in the image).
   State assumptions; no build.
5. Verdict: SAME_SOURCE / DIFFERENT_VERSION / UNKNOWN, net estimate, what owners would
   change (spec/CMake of which packages).
Output `experiments/tflite_duplicate_2026_12_18/` (REPORT.md + CSV), report ≤ 8 lines.

## T2 — I-1 step 0: stock LLD identity (read-only)

Exactly step 0 of `pm/CODEX_TASKS_2026-12-18_ICF_V2_PACKAGE.md`: RPM/SRPM/VCS of the GBS
target LLD (`/emul/usr/bin/lld`, SHA `f31dd87b…`, Base `20261214.053108`); for each of
`patches/03`, `04`, `05`, `05b`, present or absent in that source (with file:line evidence).
If 03 is present and 04 absent, say so explicitly: the shipped toolchain then defaults to
Safe ICF with the known ARM EHABI misfold defect.
Output `experiments/icf_v2_package_2026_12_18/step0/`, report ≤ 5 lines.

## T3 — wrap-up of finished research items

1. Clang option all-green: in the existing L6 build tree
   (`experiments/clang_shared_libgcc_option_2026_12_10/`), build the missing `llvm-dis` and
   `llvm-objcopy`, re-run the same Clang Driver test set for Baseline and L6.
   Gate: L6 has 0 failures and no test that passes on Baseline fails on L6.
   Record counts in an `L6 all-green` section of that REPORT.md.
2. Dynsym patches: export the five accepted Candidate spec changes as patch files
   (`patches/12-dynsym-grpc-spec.diff`, `13-…-inference-engine-tflite`, `14-…-nnfw`,
   `15-…-webapi-plugins`, `16-…-nnstreamer`), each with its generated map(s) or the
   generator command and input SHA; add rows to `patches/README.md` in the existing table
   style (scheme, base NEVR, description, origin directory). Regenerate from the kept
   Candidate build inputs if a diff is not in git; do not rebuild.
Report ≤ 6 lines.

## Rules

Follow `pm/CODEX_TOKEN_RULES.md`. Read-only public downloads from the two snapshots and
public Git only, URLs + SHA recorded. No GBS package build, no device, no QuickBuild,
no Gerrit/upstream, no upload, no Orderfile directories or locks, no edits to the HQ report,
weekly, matrix or research summaries. sudo only via the user's terminal.
