# RPi4 headed ARMv7l image A/B and G0 plan — not executed

## Admission

Use one identified Tizen RPi4, a reserved idle test window, reliable serial/SSH recovery, known bootable backup, and separate authorization for any flash or device write. Freeze the exact Baseline, ICF and RELR archive SHA-256 from REPORT.md, accompanying boot/kernel image, image manifest, loader/libc versions, kernel, page size, package manifest and test workloads. The three current images are **exploratory** comparisons because Base dependencies differ; a matched parent-only Baseline is required for causal image-level acceptance. Do not run if another session is using the device.

## Execution order

1. Record device serial/board identity, `uname -a`, `/proc/cmdline`, `/proc/meminfo`, `/proc/swaps`, loader/libc ELF SHA-256, installed RPM package manifest, mounted partitions and image build identity. Compare with frozen build inputs. Abort attribution if identity mismatches.
2. In the **Baseline** leg, once the device is stable idle, collect G0 **at least three times** with timestamps and workload markers: `/proc/meminfo`, `/proc/swaps`, and, for each accessible `/proc/<numeric PID>/`, `smaps`, `smaps_rollup`, `maps`, `status`, `stat` starttime and `exe` target. Read only; preserve permission failures and disappearing PIDs. Capture the same in candidate legs for A/B. PSS must be summed per mapping/process, not multiplied by mapping process count. Associate a PID with its starttime to detect reuse. Group file mappings by device/inode and ELF path/hash; retain path aliases and deleted mappings. For shared libraries report summed PSS, Private Dirty, Shared Clean, SwapPss, executable mapping RSS, and unique mapping-process count. Record the cohort and missing data, and keep raw snapshots so non-atomic drift can be audited.
3. Record 3–5 stable idle intervals per leg after a fixed settle period. Use alternating image order if flashing/recovery logistics allow, and log cache/temperature/frequency/load state. Distinguish process cold start from confirmed cold file cache; never call a fresh process a cold-cache run without evidence. Do not use `drop_caches` or governor changes.
4. Measure boot time with one fixed definition and source of truth (power-on/bootloader through a specified service-ready marker), plus key app launch times and service-ready times. Record each raw run, CPU user/system time, major/minor faults, cgroup/whole-system CPU, crashes, OOM and swap events. Avoid probe overhead during timing; measure memory in separate steady-state intervals.
5. Exercise functionality and stability for geocoding, LWE/UI/JS/network/media, nsjail security positive/negative cases, system boot, package/service startup and key user flows. Stop immediately on loader errors, crash loops, OOM, security failure or inability to restore the baseline.
6. After each leg verify mapped files and package identities again. Keep raw CSV/JSON, `/proc` snapshots, command log, wall-clock stamps, event logs and hashes. Compare per-process and system aggregates, preserving individual repetitions, variance and device state. Mark small-sample p95 exploratory. Do not claim product No-Regression from these pilot observations.

## G0 handoff

Deliver immutable raw Baseline `/proc` snapshots plus an aggregation table keyed by `boot_id`, capture timestamp, PID/starttime, mapping device/inode and ELF SHA-256. Join the measured library paths to existing ELF Inventory, `.text`/`.rodata`, `.dynsym`/`.dynstr`, dynamic relocation size and DT_NEEDED. Rank System PSS, Private Dirty, Shared Clean, code RSS, SwapPss and process count without double-counting shared memory. Hand off the derived TOP 30 and raw evidence paths to Sessions B/D. If `/proc/*/smaps` is inaccessible under the authorized identity, record coverage and stop rather than changing device security settings.

## Pilot decision rules

Report raw values and differences for every metric. Function, loader, security and stability failures take precedence over size or speed changes. Treat noisy or state-confounded results as INCONCLUSIVE. A formal acceptance plan needs a matched baseline, pre-frozen thresholds, enough independent device sessions and target-device regression tests. The existing single-library RPi4 pilot and any QEMU results do not satisfy those gates for these images.

## Session D package follow-up

The G0 Baseline snapshots also serve the libpsl and Bluetooth follow-up where device, image, workload state and measurements match. Run the package candidates in separate A/B rounds after G0 admission and authorization for the package changes. The linked plan supplies the target processes, function and binding checks, measurement windows and rollback evidence for those rounds. [Session D device validation](../../dso_lightweight/DEVICE_VALIDATION.md)
