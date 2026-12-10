# RT2c retry — same-image relocation page exposure

**Status: PASS for the bounded census (E5 device smaps plus E3 exact-image ELF parse).** Three idle snapshots were taken from the same boot and image as RT2a/b using the saved G0 capture method. SDB root debug mode was used only for cross-process `/proc` reads and restored successfully to original UID **5001**. Compressed raw `/proc` files and copied ELF remain only on local NVMe; the public [Top 30 CSV](rt2c-top30.csv) contains system file paths, SHA-256, page counts and KiB aggregates.

## Capture and identity

The device stayed on Tizen 11 headed ARMv7l, Linux 6.12.80, 4 KiB pages, with the same boot ID throughout (raw boot ID retained locally). The three compressed snapshot SHA-256 values are `36c4937f70471126b98f130e1b90e225d0895b40f2397ab9702c110452e6b1f3`, `6c33aa6affce47b26bd46d265a2daaa12028d96390ffc4498140ab30ce007965`, `159451526c6a0d25c82c1c7701dcf9bd4864b4346b2292d013c8295b583a7bfd`. Capture durations were 15.787, 19.544, 16.083 seconds. The valid userspace process counts were 51, 50, 51; 49 formed the same `(PID, starttime)` cohort. The excluded entries were mostly kernel threads with empty maps, plus 2/4/2 unreadable or exited process records. No PID-reuse or mapping-drift record entered the aggregate.

| Stable cohort metric | Snapshot 1 | Snapshot 2 | Snapshot 3 |
|---|---:|---:|---:|
| PSS (KiB) | 174,553 | 174,759 | 175,030 |
| Private Dirty (KiB) | 137,916 | 138,148 | 138,412 |
| MemAvailable (KiB) | 7,045,604 | 7,042,372 | 7,041,492 |

The Top 30 were selected by median **mapped-file Private Dirty** over three snapshots, excluding a pseudo file mapping. Every selected path was copied read-only after its live device/inode matched the mapped identity; the device SHA matched the local copy. All **30/30** files were little-endian ELF32 ARM and parsed successfully. Independent `readelf -Wr` checks matched the parser's `R_ARM_RELATIVE` counts for `libcrypto.so.3` (22,493), `libstdc++.so.6.0.33` (1,074) and the graphics driver DSO (16,599). There were zero duplicate or out-of-writable-segment relocation targets in the 30. The full selected-manifest SHA-256 is `48d177749fd322e38dc0158d8fee68670de41cc80748827bccde52dab0376747`; the G0 file-hotspot aggregate SHA-256 is `d0e5937b45a7a1a167fc4c4b857955ef8aa788e2bbf7c0f2fd2735e8820f8ee3`.

## Page exposure versus observation

For each ELF, the parser unions **eager** dynamic relocation target pages inside writable PT_LOAD. `R_ARM_JUMP_SLOT` is eager only if `BIND_NOW` is present. The static page count is multiplied by the largest observed mapping-process count; this is a **process-page exposure index**, not unique physical pages and not a lower bound on measured Private Dirty. A process can share a dirty page after fork, and the process maxima and median dirty values need not come from the same snapshot.

| ELF | Median Private Dirty (KiB) | Eager pages × processes | Exposure (KiB) | Relative / symbol targets |
|---|---:|---:|---:|---:|
| `/usr/lib/libcrypto.so.3` | 2,088 | 58 × 12 | 2,784 | 22,493 / 9 |
| `/usr/lib/libstdc++.so.6.0.33` | 1,124 | 6 × 43 | 1,032 | 1,074 / 3,234 |
| Graphics driver DSO | 1,088 | 67 × 4 | 1,072 | 16,599 / 111 |
| `/usr/lib/libxml2.so.16.1.1` | 932 | 6 × 37 | 888 | 2,024 / 149 |
| `/usr/lib/libgio-2.0.so.0.8000.5` | 848 | 6 × 39 | 936 | 1,703 / 38 |
| **Top 30 total** | **17,508** | **4,660 page-process incidences** | **18,640** | **54,928 / 5,977** |

Among the 30, 23 observed Private Dirty values were below this exposure index, six above, and one equal. The aggregate ratio 17,508/18,640 = **0.939** is not a causal percentage of dirty memory explained by relocations. Relative relocation pages contribute 4,460 weighted incidences; symbol-class pages contribute 1,844. These classes overlap and **must not be added**. Pages touched only by relative relocations contribute 2,237 weighted incidences; symbol-only pages contribute 41. These are static current-state page incidences, not recoverable savings. The data therefore **do not establish** that relative relocations are the dominant cause of measured Private Dirty, even though relative targets dominate the relocation count. The largest single discrepancy is `libcrypto.so.3`: static exposure exceeds observed Private Dirty by 696 KiB, directly illustrating the counting mismatch.

## Gate interpretation and cleanup

The prior M1 comparison had only seven exact SHA matches because its rootfs and old G0 device image differed. This run resolves that specific version mismatch for the selected 30, but remains an idle snapshot and cannot establish per-relocation causality. The parser follows M1's ARM32 REL/RELR and writable-page logic. `rt2c-summary.json` retains raw-evidence hashes, cohort counts and non-additive totals. No system PSS benefit is inferred from static bytes.

At admission, load averages were 0.14/0.12/0.09, governor `schedutil`, temperature 39.4 °C and MemAvailable 7,047,084 KiB. Before cleanup, boot and image were unchanged; load was 0.25/0.39/0.32, temperature 38.0 °C, MemAvailable 7,045,792 KiB, UID 5001 and no own test process remained. The exact owner-only private directory was verified as a real owner-owned directory, then removed; after cleanup it was absent, no own test process was present, UID remained **5001**, governor remained `schedutil`, temperature was 35.5 °C and MemAvailable was 7,043,120 KiB. Total elapsed session time was approximately 25 minutes, under the three-hour cap. Raw end-state hashes: before cleanup `85a7eb9d1955f358a2c2a9fd1ed5c787d44b18624a2b455533916aa718e6bfaf`, after cleanup `e5cbd88872f71891d0535418f51a122c8601e54ea54ea85b6f58cc1777a6d583`; root-restore record SHA-256 `8a013297ec0ccbddd86baf6381f4504939005a270df2e4fe257f928a7eaba42e`.

No HQ or matrix file was modified. PM can cite RT2a/b as bounded hardware mechanism and private GStreamer device observations, and RT2c as a same-image page-exposure check; none is a product image memory saving.
