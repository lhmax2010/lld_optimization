# Matched-image RPi4 A/B: narrowed memory endpoints

**Plan only; no deployment or device command authorized by this document.** Use the identified RPi4 and a reserved idle window after separate flash/deployment approval, verified rollback image, and a matched parent-only Unified Baseline. Freeze image, kernel, loader/libc, package manifest, page size, workloads and raw artifact hashes before the first run. Record any Base/Unified dependency drift; exclude non-matched files from causal conclusions.

## Priorities and collection

| Experiment | Primary direct endpoint | Secondary/context endpoint | Mechanism and caution |
|---|---|---|---|
| Guarded RELR | Per-affected-file mapping PSS and RSS, loader/dlopen CPU time, minor/major faults | Target mapping Shared/Private Clean, Private Dirty, load latency | Read-only relocation metadata may disappear from resident file pages; no presumption of fewer relocated dirty pages. |
| Safe ICF | Executable mapping RSS/PSS for folded ELF, related `.data.rel.ro` mapping pages, relocation-target page residency | Function workload CPU/latency, PT_LOAD and RELRO mapping changes | Folded code and relocated read-only data are distinct; `.data.rel.ro` bytes/page extents from ELF are not physical residency. |
| Both | Loader errors, actual mapped ELF hashes, ABI/export/version, W^X, RELRO/BIND_NOW, services and workloads | System PSS, MemAvailable, SwapPss, idle CPU | System PSS is auxiliary and must not be used to hide a targeted regression. |

For each leg, retain `/proc/<pid>/maps`, `smaps` and `smaps_rollup` where authorized, `stat` starttime, boot ID, mapping device/inode/path, target ELF SHA-256, timestamp, workload/READY/DONE markers and collector duration. Group by PID+starttime and mapping identity. Sum per-process PSS once; count unique mapping processes; record missing or drifting PIDs instead of zero-filling. Collect memory after a stable business barrier in a separate run from latency sampling, and capture at least three stable idle intervals per image as context. Record raw repetitions and observed spread. Validate target library is actually loaded, especially for LWE and nsjail.

Use fixed, alternating legs and record order, cache state, ambient load, CPU frequency, temperature and session identity. Do not describe a new process as cold file cache without evidence. Do not use `drop_caches`, change governor, or stress the device. A short collector-on/off control must estimate probe CPU/time/memory overhead and non-atomic snapshot drift before interpreting small differences. If effect size is comparable with collector overhead or within-session spread, mark INCONCLUSIVE; do not increase tests indefinitely. Independent G0 work by Session B is context for process selection and noise, **not** a Baseline image leg or a substitute for A/B.

## Hard gates and stop conditions

1. Compare running image and mapped file identities with frozen manifests. A mismatch blocks image attribution.
2. Loader smoke and basic boot/service startup must pass for each variant. Candidate loader failure, crash loop, OOM, unexpected swap storm or inability to restore Baseline stops testing.
3. Exercise geocoding business oracle and malformed numbers, LWE UI/render/JS/network/media/plugin flows, and nsjail namespace/seccomp/cgroup/Smack positive and negative cases. A missing oracle is NOT_TESTED, never PASS.
4. Check ABI exports, symbol versions, SONAME/DT_NEEDED, RELR loader requirement, GNU_RELRO, BIND_NOW, GNU_STACK, PT_LOAD permissions/W^X and TEXTREL. Security or function failures block promotion regardless of size.
5. Record boot and key service startup times and stability events. Performance/memory signs need the same workload, process cohort and loader/dependency versions. Small-sample p95 is descriptive only.

## Result decision

Publish separate rows for RELR direct mapping/cpu/fault endpoints, ICF code and `.data.rel.ro` endpoints, system auxiliary metrics, and each hard gate. Include n, raw values, delta, observed spread and reason for PASS/FAIL/INCONCLUSIVE/NOT_TESTED. Do not turn the prior single-library pilot into whole-system PSS or performance gains. A product recommendation needs matched static attribution plus device loader, startup, business, ABI, security and nsjail functionality evidence.
