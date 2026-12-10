# O2 — ARM EHABI aware ICF v2 local prototype

**Status: PASS (local static prototype); evidence: E4.** Product adoption remains blocked by ARM exception execution, ABI, and image regression gates. This result is not a runtime memory measurement.

## Change and controls

The patch compares an input `.ARM.extab` section's bytes and its relocation offset, type, target symbol identity, and implicit addend before permitting otherwise eligible ARM function sections to fold. Unsupported encodings, missing associations, and ambiguous relocations still refuse folding. CANTUNWIND and supported inline unwind retain the earlier repaired behavior. Only the local copy of LLD and its ARM lit test changed; the formal correctness patch was untouched. The patch applies cleanly to the saved repaired source (`git apply --check`).

The saved original LLD reproduced the original ELF SHA-256 for **169/169** inputs before the v2 candidate was linked; excluded inputs: **0**. The same inputs and link commands were reused. Candidate LLD SHA-256: `b5ae2d4bf338300f939977e3946c1af5d5a6612716d55fcb4dd3685773ee1d90`. Serial candidate relinking succeeded for **169/169** inputs. Build completed **2154/2154** Ninja steps; maximum resident set during build was **2,294,056 KiB**. Focused lit tests passed **3/3** (ARM descriptors, ARM exidx offset, non-ARM boundary). The previously saved D2 positive-control self-test passed **5/5**; a new check of five old-linker DIFFERENT pairs found none folded as the same pair by v2 (**5/5**). These controls do not replace the full `check-lld` suite.

## Measured static comparison

| Component | Inputs | Original folds | Repaired folds | v2 folds | Original `.text` delta | Repaired `.text` delta | v2 `.text` delta | v2 retention of original saving |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Dali3 3.0.0 | 10 | 3,101 | 2,454 | 3,066 | −120,364 B | −72,820 B | −119,104 B | 98.953% |
| GStreamer 1.24.11 | 159 | 104 | 101 | 101 | −15,180 B | −14,892 B | −14,892 B | 98.103% |

The repaired Dali3 retention was **60.500%**. For Dali3, PT_LOAD file-byte deltas against the same R0 baseline were original −223,812 B, repaired −171,060 B, v2 −222,324 B. GStreamer PT_LOAD deltas were −17,616 B, −17,296 B, and −17,296 B respectively. These are sums over tested ELF outputs, not RPM, image, or PSS results.

The saved D2 input-level auditor classified **3,167/3,167** v2 selected/removed `.text` pairs as `SAME`, including **592** pairs with extab references. `DIFFERENT=0`, `UNPARSEABLE=0`, and all **169/169** candidate unwind tables parsed. The old-linker audit had identified 77 DIFFERENT pairs; the v2 selected/removed pair set is different, so fold counts alone do not establish correctness. The input-level audit is the relevant static check. It does not execute a C++ throw, forced unwind, or personality handler.

## Reproduction and evidence

Public artifacts: [patch](ehabi-icf-v2.patch), [relink driver](relink_v2.py), [input auditor](audit_v2.py), [comparison analyzer](analyze_v2.py), [per-ELF comparison](compare-169.csv), [audit summary](audit-summary.json), [positive controls](positive-controls.json), and [evidence hashes](EVIDENCE_SHA256.json). Raw build, lit, linker, and full input-audit logs remain in local scratch; the public report contains no private build paths.

**Remaining gates:** full `check-lld` was NOT_TESTED; ARM C++ throw/catch and forced-unwind runtime, component behavior, RPM packaging, and corrected-image behavior were NOT_TESTED. The v2 patch is a research candidate, not a formal submission. Before component-level adoption, run full standard regressions, an ARM exception test suite, ABI/security comparison, and representative package build under the corrected linker.
