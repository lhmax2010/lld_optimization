# ARMv7l ThinLTO benchmark bundle

`bench_codec.c` is compiled once per API with native ARMv7l Clang/LLD, without LTO. The same benchmark binary is copied to both variants. The library is selected solely through the private bundle's `LD_LIBRARY_PATH`; system libraries are not replaced.

| Package | Workload per iteration | Timing loops | Device timing plan |
|---|---|---:|---|
| libpng | Generate deterministic 512×512 RGB, PNG encode/decode, verify all pixels | 10 | 10 ABBA/BAAB blocks, 20 fresh processes per variant |
| json-c | Parse 5,000 deterministic JSON objects and validate a field | 50 | Same |
| libwebp | Generate deterministic 512×512 RGB, lossless WebP encode/decode, verify all pixels | 5 | Same |

`run_device.sh` also has a separate `memory` mode: three fresh processes per variant, with `smaps`, `smaps_rollup`, `maps`, `status`, and `meminfo` captured after the workload while the benchmark waits three seconds. The C benchmark has a 60-second alarm and bounds its iteration count. Timing mode does not sample `smaps`. The script records CPU frequency, temperature, and load when exposed by the device. It does not alter governor, cache, system libraries, or security policy.

The bundle contains `baseline` and `thinlto` subdirectories, each with `bench`, private `libs`, and `SHA256SUMS`. Before device deployment, verify image/toolchain/loader/libc identity, permissions, free space, screen/UI state, and absence of competing tests. Deploy only to an approved private test directory. Run separately for each package, for example:

```sh
sh run_device.sh libpng /private/thinlto-bundles /private/results/libpng-timing timing
sh run_device.sh libpng /private/thinlto-bundles /private/results/libpng-memory memory
```

Repeat with `json-c` and `libwebp`. Preserve all `timing.jsonl` rows and memory snapshots. Compare paired blocks and report each variant's sample count, median, range, CPU time, page faults, mapping identity, PSS, RSS, and Private Dirty. Treat this as an exploratory device pilot until package business tests and EHABI/ABI gates are complete. QEMU results in this directory verify function only; their timing fields are invalid for performance conclusions.

After copying the raw result directories back to the workstation, run `python3 analyze_device.py libpng TIMING_DIR MEMORY_DIR OUTPUT_DIR` (and repeat for each package). It checks the exact 20/20 timing and 3/3 memory sample counts, checksum equality, mapped target library, and PID start time before reporting raw CSV and descriptive statistics. The observed p95 of 20 samples is descriptive only.

**Status:** scripts and bundles are prepared; no device was contacted and no real ARM performance data exists in this experiment.
