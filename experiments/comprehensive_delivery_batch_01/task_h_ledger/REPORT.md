# Task H — Binary difference audit and delivery ledger

`binary_diff_report.py` reads an existing paired-ELF CSV, records its SHA-256, row count, pair/source status, sum of numeric ELF deltas, and the largest decreases/increases. It does not rescan images, trigger builds or gate CI. A size difference is explicitly an observation, not an optimization attribution. Missing numeric cells are counted as unknown and excluded from the sum.

## Self-test on saved data

| Input | SHA-256 | Rows / numeric pairs | Reported ELF delta | Interpretation |
|---|---|---:|---:|---|
| GStreamer 1.24.11 official dependency-root ThinLTO pair | `9b20bac600f83e316cf419a46021229f50150ede5a596507dd414b89f5fe9693` | 157 / 157 | −107,556 B | Component A/B only; main RPM and ABI ledger must be read separately. |
| Guarded RELR 1247737/1245047 image pair | `1d0e77bc6b9547288b466fc916214496711c2b67a0373dd7f4117625bde6bec6` | 2,838 / 2,838 | −6,783,840 B | Pair status states Base environment differs; no strict whole-image causal claim. |

Outputs are `gstreamer-thinlto-binary-diff.md` and `relr-image-binary-diff.md`. The report displays pair status so a CI summary cannot silently turn drift into a single-variable PASS. It is deliberately advisory; ABI, loader, security, build identity and runtime gates remain separate.

[Capability matrix](../CAPABILITY_MATRIX.md) and [delivery matrix](../DELIVERY_MATRIX.md) register research and actual delivery level without claiming formal merge or product enablement. New Unified LTO, CREL, build-cache, C++ exception/RTTI, TLS, DWARF 5/split DWARF, RELR PIE and AArch64 AUTH_RELR directions are **E0 only** and have no invented performance gains.
