# G-7: image-wide inventory of dlopen-only plugin DSOs (read-only)

## PM audit of G-6 (2026-12-17)

G-6 (`ad4fa59`..`3a0f3c8`) accepted as valid (host build + QEMU). Verified from
`size-ab.csv`, `resolution.csv`, `loader-only-symbols.csv` and the extracted RPMs:
- Baseline 45/45 ELF identical to the published RPM; LLD 22.1.8 SHA `f31dd87b…`.
- Candidate: only the 40 leaf links changed; 5 protected DSOs + `desc_gentool` identical.
- 45 ELF 14,357,856 → 12,818,956 B (−1,538,900 B, −10.72%); runtime RPM
  2,493,088 → 2,270,468 B (−222,620 B, −8.93%). Strict ABI PASS; `XW_Initialize`
  global 40/40. `desc_gentool` output identical in-build and under QEMU (6,858 B, 44 entries).
- Bluetooth RTLD_NOW FAIL on both arms = pre-existing component defect, not ours.
  PM check: neither arm's 45 DSOs define `_ZNK8picojson5value2isIlEEbv` /
  `_ZN8picojson5value3getIlEERT_v`; the Baseline DSO has no BIND_NOW and both are
  `R_ARM_JUMP_SLOT` (lazy), so production RTLD_LAZY loads succeed and the first call
  of `GetListenerHandle` (`src/bluetooth/bluetooth_util.cc:36–42`) would fail on
  either arm. Owner item. Undefined lists are identical across arms.

Dynsym now holds on 4 packages: gRPC, inference-engine-tflite backend, nnfw backends,
webapi-plugins leaves. The remaining G-2 top-10 entries are SDK libraries
(nntrainer, ICU, dali3-ui-foundation, OpenUSD) or prebuilt/vendor. Next is a
systematic search for more plugin-style DSOs.

## Steps (read-only; reuse G-2 image inventory, no build, no QEMU)

1. From the G-2 image ELF inventory, select DSOs with: 0 DT_NEEDED consumers in the
   image; no `.so` development symlink or `.pc` file pointing at them in any `-devel`
   RPM of Unified `20261214.135307` / Base `20261214.053108`; Tizen toolchain LLD
   provenance (exclude vendor/bundled linkers such as Chromium/V8).
2. Exclude packages already done: grpc, inference-engine-tflite, nnfw, webapi-plugins.
3. Per source package: DSO count, `.dynsym + .dynstr + .gnu.hash` sizes, estimated
   proxy with a whitelist of currently imported names + D-13 rules (no dlsym names yet),
   loader candidates found by path literal search in image ELFs, plugin directory.
4. Rank by proxy; keep packages ≥ 50,000 B. For the top 5, list the loader's dlsym
   names if found in one public source file lookup; otherwise UNKNOWN (do not dig further).
5. Recommend up to 3 packages for a G-5-style preflight, with the reasons.

Output: `experiments/dynsym_rollout_g7_2026_12_17/` (`candidates.csv`, `top5.md`,
`REPORT.md`); one commit; report ≤ 10 lines.
