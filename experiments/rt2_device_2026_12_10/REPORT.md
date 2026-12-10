# RT2-D device retry — completed

The retry after the target became reachable completed all three bounded subtasks. The prior connection failure is preserved below as a separate historical attempt.

| Subtask | Retry status | Evidence | Result |
|---|---|---|---|
| [RT2a](RT2A.md) | **PASS** | E5 | Three division variants, 10 measured pairs per comparison; checksums equal. |
| [RT2b](RT2B.md) | **PASS** | E5 | Private GStreamer A/B, two 10-pair timing workloads and three separate PLAYING-state memory samples per side. |
| [RT2c](RT2C.md) | **PASS** | E5 smaps + E3 ELF | Three same-image snapshots and 30 SHA-verified ARM ELF page-exposure comparisons. |

The session ended with unchanged boot/image, restored SDB UID 5001, no own test processes, and removal of the sole private device directory. Raw device evidence and copied binaries remain only on local NVMe. No product-level performance, PSS or deployment claim follows from these exploratory results.

## Historical attempt: connection BLOCKED

**Overall: BLOCKED. Evidence E0 (local SDB command responses only).** The requested `main` was fast-forward checked and contains `ac08095ea96e66abef5350b8d14a9e717e8aca1f`. The sole authorized target is identified here only as `<device>`. No target program, benchmark, memory capture, root debug mode, or device write was started.

## Admission and gate interpretation

The first targeted `sdb -s <device> shell id` returned “target not found / serial number wrong”. A targeted `sdb connect <device>` then reported “failed to connect to remote target”; its process exit code was **0**, but the explicit failure text is authoritative. The **one permitted connection retry** produced the same failure. In line with the task's stop rule and the earlier G0 handling of this SDB behavior, this is a failed connection, not a successful admission. No other device, port, transport or discovery path was tried.

Only three raw command-response files were created in local NVMe scratch; they are not published. SHA-256:

| Local evidence | SHA-256 |
|---|---|
| Initial targeted shell response | `6318ccda1719b97d8f51c1feafad0429818c69cd41fb84fba6160ede7567ed62` |
| Connection attempt 1 | `49cbf701e7ed4183a48e96c7322c937f992668ce8f37246c6fc043e97b2265fe` |
| Connection attempt 2 | `49cbf701e7ed4183a48e96c7322c937f992668ce8f37246c6fc043e97b2265fe` |

## Subtask status

| Subtask | Status | Evidence | Result |
|---|---|---|---|
| RT2a — division helper timing | **BLOCKED** | E0 | No admission; S/D/H binaries, checksums, per-division ns and ratios **NOT_TESTED**. |
| RT2b — GStreamer process A/B | **BLOCKED** | E0 | No payload upload or loader check; latency, CPU time, PSS, Private Dirty and confidence intervals **NOT_TESTED**. |
| RT2c — same-image relocation pages | **BLOCKED** | E0 | No snapshots or ELF copies; Top 30 device comparison **NOT_TESTED**. |

## Start/end state and cleanup

Boot ID, image version, uptime, load, governor/frequency, temperature, MemAvailable, CPU features and device use are **UNKNOWN** at both ends because SDB never established a session. Therefore the idle gate could not be evaluated. No private directory or file was created on the device; no process was started there. `sdb root on` was never invoked, so no root mode needed restoration and the final device UID is **UNKNOWN**, not asserted to be restored. The local NVMe files are retained as raw evidence. This run ended well within the three-hour cap.

## Next step and PM/HQ suggestion

Once the authorized target is reachable over the same SDB path, rerun admission from the beginning, including identity, idle state and original UID, before any payload construction or upload. Do not carry forward a presumed device state from this blocked attempt. Keep RT2a/RT2b/RT2c out of performance, memory and product-result tables; no HQ or matrix file was modified.
