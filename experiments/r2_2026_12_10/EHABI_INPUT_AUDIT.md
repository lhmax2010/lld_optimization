# D2: Input-level ARM EHABI audit of Safe ICF folds

**Static EHABI description check: PASS for this saved component input set.** The repaired LLD's R2 `--print-icf-sections` logs contain 2,555 `.text` removals: 101 GStreamer and 2,454 Dali3. The input-level auditor classified **2,555/2,555 (100%) SAME**, with 0 DIFFERENT, 0 NO_EXIDX_BOTH and **0 UNPARSEABLE**. This upgrades T2's unnamed-fold static description status for these saved links only. Actual ARM exception handling, component function, RPM/image behavior, PSS and performance remain **NOT_TESTED**.

| Component | Arm | Printed `.text` folds | SAME | DIFFERENT | NO_EXIDX_BOTH | UNPARSEABLE |
|---|---|---:|---:|---:|---:|---:|
| Dali3 3.0.0 | R2, repaired | 2,454 | 2,454 | 0 | 0 | 0 |
| GStreamer 1.24.11 | R2, repaired | 101 | 101 | 0 | 0 | 0 |
| Dali3 3.0.0 | R3, original LLD | 3,101 | 3,024 | 77 | 0 | 0 |
| GStreamer 1.24.11 | R3, original LLD | 104 | 104 | 0 | 0 | 0 |

The old-linker R3 result supplies an adversarial control: **77 different input EHABI descriptions were folded in Dali3**, while the repaired R2 contains none. D1 independently found 37 DIFFERENT named old-only groups; a named group may encompass multiple input section folds, so 37 and 77 count different units and must not be equated.

## Method and self-test

[`icf_input_ehabi_audit.py`](icf_input_ehabi_audit.py) parses each printed selected/removed input object and section, including members of static archives. It reads the ELF32 ARM relocatable section headers, uses each `SHT_ARM_EXIDX` section's `sh_link` to find its associated `.text` input section, and checks the first-word `R_ARM_PREL31` relocation and implicit addend. It compares `EXIDX_CANTUNWIND`, inline unwind word and personality-marker identity. An absent input exidx is treated as linker-generated CANTUNWIND. For extab references it normalizes extab relocation sites and compares the table bytes plus resolved relocation targets, which include personality/LSDA references when present. An ambiguous or unsupported representation is classified UNPARSEABLE, never SAME.

No R2 folded pair referred to extab; the original R3 log included 598 pairs with at least one extab reference. The static PASS therefore does not depend on accepting any extab-reference fold under the repaired linker. Input object resolution and signature checks yielded no missing or unparseable R2 pairs. A section-level SAME result means the parsed input unwind descriptions agree; it is **not** a complete C++ ABI or runtime exception test.

Independent self-test against the existing named/output-level audit: all **5/5 D1 old-linker positive examples** matched a unique R3 input pair classified DIFFERENT (typically explicit CANTUNWIND versus inline word `0x80b0b0b0`). Of T2's 397 prior SAME named groups, 394 could be directly identified in R2 printed pairs, and every such pair was input-level SAME. Three named groups could not be mapped directly by symbol-name matching to a printed pair; they are **not** counted as a self-test PASS, although all 2,555 printed section folds were audited. See [self-test JSON](EHABI_INPUT_SELFTEST.json).

[Summary CSV](EHABI_INPUT_SUMMARY.csv) gives the arm/component counts; [raw CSV hashes](EHABI_INPUT_RAW_SHA256.csv) bind the complete 2,555-row R2 and 3,205-row R3 local records. Full per-fold rows, input object paths and linker logs remain in local evidence storage. The script is generic and requires a local manifest; no private build path is embedded in it.

## Remaining gates

This audit supports component-level **static EHABI description consistency** for the repaired Safe ICF linker on the saved inputs. It does not authorize a default Safe ICF policy. Before product use, test actual ARM C++ throw/catch and forced unwind paths, component functionality, ABI/security behavior, and a corrected image under the target loader. The prior pre-fix image's measured size changes cannot be presented as repaired-image benefits.
