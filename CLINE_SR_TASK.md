# ClineSR task -- ARM32 GBS Dual Orderfile Workflow independent acceptance

You are running inside the company intranet. Independently reproduce the Google-compatible and LLVM-native workflows from the approved dual-workflow candidate using the approved intranet Tizen GBS repositories and an empty build root. Treat the included historical summaries as comparison context. Current status is **PENDING_MANUAL_EXECUTION** until you actually run the work and the operator reviews your local evidence.

## Starting inputs and constraints

- Obtain the approved immutable GitHub repository, branch and commit from the operator after publication. Follow [INTRANET_EXECUTION_GUIDE.md](INTRANET_EXECUTION_GUIDE.md) exactly. GitHub clone, fetch and pull are permitted. Git push, pull requests and uploading data to any external service are forbidden.
- Keep all reports, raw profiles, Orderfiles, binaries, logs, paths, device identifiers and results inside the intranet. The human operator reads and approves the outcomes locally.
- Use matching ARMv7l Tizen packages and LLVM/LLD 22.1.8. All linked and compiled ARM32 code must come from GBS. Use FFmpeg 8.0.1 from its upstream source with the verified tarball SHA, approved synthetic media or the [locally generated inputs](fixtures/GENERATE_LOCALLY.md), and approved toolchain/system dependencies. Do not reuse an external or historical Profile, Orderfile, ELF, Map, build root, or benchmark binary.
- Use fresh isolated build/output directories. G and N must both pass with a shared sealed uninstrumented H.264 Release built in this run. Do not change LLVM, target system libraries, Kernel or DTB. Only deploy the approved isolated device harness and RPM contents if the operator has separately authorized the exact target.
- The MPEG-2 same-collector comparison, original H.264 dual-workflow comparison and H.264 five-arm crossover are separate historical summary sets. Do not pool their results or claim the Tizen implementation reproduces the exact native HQ WebEngine collector.

## Execute and verify

1. Verify the candidate and fixture hashes. Record the source commit, GBS configuration hash, package versions, host LLVM tools and ARM ABI. Build and test the two-TU GBS demo from the package.
2. Build the common uninstrumented FFmpeg H.264 baseline and collect its Build ID, RPM digest and Release closure. Require ICF/CDSort off and the recorded real response.
3. Run Google-compatible through GBS Entry Training, four real capture processes, ARM/Thumb offset symbolization, Chromium clustering, exact Release identity projection, optimized GBS RPM and QEMU/layout validation. Record all output paths and hashes, real Entry observations, drop count, TSV identity coverage, actual placement and pixel hashes.
4. Run LLVM-native through GBS Temporal Training, four real profraw captures, verified merged and startup profdata, native BP generation, exact Release identity projection, optimized GBS RPM and QEMU/layout validation. Show the actual indexed traces, Build ID, order, exclusions, linked ranks and pixels. Optionally check N1 statically and functionally. N1 is experimental and does not replace N0.
5. Verify shared Release identity, exact closure and command equality aside from the order input, actual Thumb placement, ABI, EHABI descriptor coverage, Thunk sizes and relevant page/ELF/RPM metrics. Validate 90 I420 frames per FFmpeg candidate. A complete failure is a blocker, not a reason to broaden name matching.
6. Run the bundled offline tests. With a separately authorized board, build the GBS measurement harness, lock the smoke schedule, validate cache, loader and first-frame checks, retain every formal row and verify cleanup. Reanalyze that new run with `benchmark/dual-h264.py analyze` as documented. Explain missing device, PMU, or first-frame measurements rather than fabricating results.

## Deliver only to the local operator

Write an English `CLINESR_ACCEPTANCE_REPORT.md` in the intranet run directory. Include:

- Candidate commit and checksum manifest and exact executed commands.
- Separate PASS, FAIL or BLOCKED outcomes for Google-compatible and LLVM-native, the GBS demo, static/functional checks and offline comparison.
- Actual native and projected list hashes, raw Profile provenance and coverage, Release/RPM/ELF/Map digests, QEMU results and any approved physical-device evidence.
- Measured comparisons, causes of failure, unsupported or unmeasured items, and the exact retained intranet-local artifact paths.
- Overall acceptance decision and pending issues. Complete acceptance requires both workflows to reproduce independently. Treat optional physical timing availability as a separate status. Do not publish anything or change the existing frozen rollback.

Stop after saving the results for manual operator review.
