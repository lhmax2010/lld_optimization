# RT2b retry — private GStreamer process A/B

**Status: PASS for the bounded device execution (E5); product performance and system memory conclusions remain NOT_TESTED.** A is the saved `gstreamer-1.24.11-42` Baseline runtime RPM payload; B is the saved G2r3 Candidate. Thirteen runtime RPMs per side were already extracted from the frozen package builds. No RPM was installed, no system library was replaced, and both payloads ran under one owner-only device directory. The two local payload archives and matching on-device copies had SHA-256 `a7a8c87060bc4dfa9c2efc6798c7a792a9b703e8ab4740d34b3180c5b4e480b8` (A) and `2d4926dce81375312807715abace22b7878e4fde015dbfff7d22c7d78ca60339` (B). The device used its own glibc 2.40 loader and libc.

## Compatibility and workload identity

Both private `gst-inspect-1.0` programs exited 0 and printed an identical plugin list: **114 plugins and 532 features** (stdout SHA-256 `bfb5455296655df606c17642842252b585f02b159acaf52d157633131b106137`). Private executable hashes were A `65ccf2a7fd3bbf231db1f9060ebd2458c15eaa9b9cab05753e0a7b7f26e8b760`, B `5085286d55989f06af71c32e165f1b7e4e23376869f904f5a4c4ada56493f14b`. `/proc/<pid>/maps` confirmed each `gst-launch-1.0`, `libgstreamer`, `libgstbase`, `libgstaudio`, `audioconvert`, `audioresample` and `coreelements` under its own private side. Local raw map-probe hashes: A `bfa8830f9c1d922f45e90a3fa98271545c1e615a3c390d715a99f01f9929a95f`, B `d64ad04e6466a88d178377d228101b5df740858e99a505ba7e32cd976bfbbdb8`.

The fixed 12-second WAV input SHA-256 was `96037a8f05c6d1ffc6fe786480e705a08f6352b4eea66a811b22f8bebcbb7178`. Both sides ran `filesrc ! wavparse ! audioconvert ! audioresample ! S16LE/44100/mono ! filesink`; output SHA-256 matched at `4f4b7c1ba22a209f2c54b68aaff483955aeea47af96b00c45a156a628573c2e6`. The fixed `audiotestsrc num-buffers=10000` pipeline with the same conversion chain also produced equal output hashes, `bd568f172faa4eae5edb9a10a19b41554ffd6163059c3cf2396a5668733f7a11`. Timing for the latter used `fakesink` to avoid output-write cost. All registry/cache/output paths were within the private directory.

## Alternating timing

Each pipeline used 11 A/B pairs pinned to CPU1, with the first pair discarded, leaving **10 paired runs per side**. Every run exited 0. Time is from the device `time -p`; confidence intervals are exploratory paired-median percentile bootstrap with 10,000 resamples (seed 12010). The full medians, IQRs, extrema, paired deltas and confidence intervals are in `rt2b-summary.json`. B/A >1 means slower.

| Workload | Metric | A median (s) | B median (s) | Paired B/A median [95% CI] |
|---|---|---:|---:|---:|
| Fixed WAV | Wall | 0.176364 | 0.178576 | 1.0122 [1.0024, 1.0249] |
| Fixed WAV | User CPU | 0.137803 | 0.144243 | 1.0001 [0.9228, 1.1704] |
| Fixed WAV | System CPU | 0.038403 | 0.033538 | 1.0024 [0.5495, 1.4729] |
| Generated audio | Wall | 0.792767 | 0.791941 | 0.9993 [0.9923, 1.0054] |
| Generated audio | User CPU | 0.763992 | 0.762443 | 0.9976 [0.9675, 1.0071] |
| Generated audio | System CPU | 0.027807 | 0.027717 | 1.0128 [0.6676, 1.9842] |

WAV wall time observed a small **1.2% regression**, while the longer compute pipeline was **无法区分**. CPU1 frequency before/after processes ranged 0.6–1.5 GHz for WAV and 1.0–1.5 GHz for generated audio; temperature ranged 37.5–40.9 °C and 38.9–41.9 °C, respectively. This small exploratory result is not a stable product performance decision. Timing raw CSV SHA-256: `13c06c2b392a1de23882dd27e441db193a614fd0b3642c611bfd1a53afd1796e`.

## Separate fixed-time memory samples

Three fresh processes per side ran a live generated-audio pipeline. The collector waited for the `Setting pipeline to PLAYING` marker, then sampled `/proc/<pid>/maps`, `smaps` and `smaps_rollup` after one second; PID start time was checked before and after. Process mapping categories were private GStreamer payload, `libgcc_s`, and other. The first collection attempt failed only in the **host parser** because it lacked multiline matching; that raw record was retained locally and excluded. An earlier three-pair collection sampled after process start but did not prove PLAYING, so it was also excluded from the accepted memory summary. All six accepted processes exited 0.

| Metric | A median (KiB) | B median (KiB) | B − A (KiB) | Observed A / B ranges (KiB) |
|---|---:|---:|---:|---|
| Process PSS | 3,180 | 3,167 | −13 | 3,180–3,187 / 3,167–3,167 |
| Process RSS | 4,432 | 4,432 | 0 | 4,432–4,432 / 4,432–4,432 |
| Process Private Dirty | 1,412 | 1,412 | 0 | 1,412–1,412 / 1,412–1,412 |
| GStreamer payload PSS | 1,608 | 1,604 | −4 | 1,608–1,608 / 1,604–1,604 |
| GStreamer payload RSS | 1,640 | 1,636 | −4 | 1,640–1,640 / 1,636–1,636 |
| GStreamer payload Private Dirty | 100 | 112 | +12 | 100–100 / 112–112 |
| `libgcc_s` PSS | 8 | 11 | +3 | 8–8 / 11–11 |
| `libgcc_s` Private Dirty | 4 | 4 | 0 | 4–4 / 4–4 |

Memory raw CSV SHA-256: `5280fadcba1ec86d4313b487aa72af668a654621b30bebf223a1af55064316c7`. Three samples per side provide only descriptive bounds; no robust memory CI or system PSS saving is claimed. The PSS −13 KiB includes changes in sharing/accounting and is not attributable solely to helper linkage. Candidate GStreamer private dirty grew 12 KiB while total process Private Dirty was unchanged, so the private-page result is mixed. A single private test process does not establish multi-process sharing benefit.

For completeness, the three-pair percentile-bootstrap 95% intervals for median B−A are: process PSS **[−20, −13] KiB**, process Private Dirty **[0, 0] KiB**, GStreamer payload PSS **[−4, −4] KiB**, and payload Private Dirty **[+12, +12] KiB**. With only three discrete samples, degenerate intervals are not calibrated evidence of a general population effect; the ranges above are the primary descriptive result.

## Gate interpretation and next step

`LD_DEBUG=libs` did not produce diagnostics for these target programs; the live `/proc/<pid>/maps` evidence is the taskbook's allowed alternative and proves the actual private DSO paths. The device `time` is Toybox and accepts `-p`, not GNU `-f`; the pilot syntax failure is retained locally and no failed run entered the measurement CSV. Full application behavior, exception unwinding and broad plugin ABI remain NOT_TESTED. This RT2b pass means the bounded private-payload test ran correctly, not that shared helper linkage should be deployed. No HQ or matrix file was modified.
