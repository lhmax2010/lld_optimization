# R6 L4 — shared libgcc helper rollout map

**Status: PARTIAL; evidence E3 for exact copied-ELF fingerprints, E4 for idle mapping counts, E2 for GOT-page projection.** This is a prioritization model. It does not assert a final linked, RPM, image or runtime saving.

## Inputs and identity

The saved D4 per-ELF CSV (`SHA-256 2ace7d217c68e33904107560a330421b398486ecc1de8e914fb3c2fbbd90358a`) has 2,837 unique primary rootfs ELF rows, previously checked against the Baseline 1247737 inventory. The [summarizer](summarize.py) rechecks path and SHA against that inventory, then joins RT2c's saved idle file-mapping counts by path. It emits [per-ELF](elf-rollout.csv) and [per-package](package-rollout.csv) tables. Copied binaries, raw `/proc`, and local path details are not published.

## Bounded numbers

| Scope | Result | Meaning |
|---|---:|---|
| ELF with a selected static helper fingerprint | 594 | D4 census subset |
| Packages containing those ELF | 267 | Installed RPM package identity |
| Nonoverlapping matched `.text` bytes | 735,400 B | Absolute static fingerprint ceiling, not realized savings |
| 32-bit division matched bytes | 409,816 B | Subset of 735,400 B; not additive |
| 32-bit division member instances | 627 | Fingerprint instances, **not** call sites |
| ELF with RT2c idle mapping records | 136 / 594 | Other 458 were not mapped in the saved idle snapshots |
| One-binding-per-member GOT model | 7,584 B | Proxy across ELF; not observed dynamic imports |
| Added GOT-page exposure upper model | 1,010 page-process incidences | 0–1 possible extra 4 KiB GOT page per mapped ELF/process; at most 4,040 KiB of address-space exposure, **not PSS** |

The model assigns one possible new GOT entry per distinct matched archive member, as in D6's accounting unit. The actual symbol/import set may differ, and existing GOT slack can absorb entries without adding any page; **zero** is the lower bound. PLT growth, additional dynamic relocations, loader writes, and changes in code-page residency are outside this GOT-only projection. The upper model is intentionally too loose for a deployment decision.

| Package | ELF | Matched bytes | 32-bit division bytes | Idle mapped ELF | GOT page-process upper |
|---|---:|---:|---:|---:|---:|
| pipewire-libs | 36 | 54,264 | 33,816 | 7 | 7 |
| gst-plugins-good | 29 | 41,948 | 17,624 | 0 | 0 |
| gst-plugins-bad | 34 | 34,700 | 14,464 | 0 | 0 |
| gst-plugins-base | 29 | 34,180 | 14,184 | 0 | 0 |
| btrfs-progs | 7 | 17,292 | 9,240 | 0 | 0 |
| glibc | 14 | 15,136 | 12,288 | 4 | 150 |
| GStreamer core | 7 | 10,672 | 3,272 | 1 | 1 |

Package order reflects static matched bytes, then idle exposure. Idle-unmapped plugins are reasonable **component-level** measurement candidates but not proven idle-memory optimizations. Core runtime `glibc` has widespread exposure and must not be used as a first rollout target merely because it matches helper bytes. D6b/G2r3's measured GStreamer relink result remains the only package-level size evidence here; it must not be added to this image-wide fingerprint ceiling.

## 32-bit division call sites

The D4 CSV counts matched archive-member **instances**, not branch instructions. The per-package CSV reports **627** such 32-bit division instances as `div32_matched_instances`, alongside matched bytes. Actual call-site counts are **NOT_VERIFIED** because stripped image ELF and member-byte fingerprints cannot distinguish every caller branch from non-call references. A call-site census requires retained object relocations or disassembly with validated symbol/target mapping. We do not relabel instance counts as call sites.

## Gate interpretation and next step

The task requests new GOT/PLT counts. D4's fingerprint rows do not prove which helper symbols a future link would import; the one-entry-per-matched-member number is a transparent *proxy* and the page calculation is a range. This preserves the intended screening purpose without claiming precise imports or dirty-page costs. The next controlled test should start with installed, frequently used packages whose exact Baseline replay succeeds, then compare actual imports, GOT/PLT pages, ELF/RPM bytes, ABI/security and per-process PSS/Private Dirty. No broad rollout follows from this table.

Suggested matrix update: list D4's 735,400 B as an image static ceiling and GStreamer D6b/G2r3 as measured package-level size; retain runtime cost and call sites as unresolved.
