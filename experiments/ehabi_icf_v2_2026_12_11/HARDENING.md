# H1 — ARM EHABI-aware ICF v2 hardening

**Status: PASS for the bounded offline toolchain/QEMU gate; evidence E4.** This is not a target-device, package or image approval. The v2 implementation from R3 was not changed; this batch adds negative lit cases and a self-written C/C++ runtime probe. Group B was not started.

## Full standard regression

| Linker source | Discovered | Passed | Failed | Unsupported |
|---|---:|---:|---:|---:|
| Repaired source, without v2 patch | 3,183 | 2,559 | 0 | 624 |
| Same repaired source + v2 patch + new negative lit | 3,184 | 2,560 | 0 | 624 |

Both runs used `check-lld -j2` on the saved LLVM 22.1.8 build trees. The extra discovered/passed test is the new ARM negative lit file. No failures require explanation. The final v2 run was made after the five-case address checker was installed. Raw logs and resource records stay in local NVMe scratch; SHA-256 values are in [evidence manifest](HARDENING_EVIDENCE_SHA256.json).

## New lit negative controls

The [lit patch](negative-lit.patch) adds [ARM assembly](lit/arm-icf-ehabi-negative.s) and two small [input](lit/Inputs/arm-icf-ehabi-negative-mutate.py) and [address-check](lit/Inputs/arm-icf-ehabi-negative-check.py) helpers. The input helper changes only the synthetic ELF32 ARM object's extab implicit addend and one relocation section to well-formed `SHT_RELA`; it does not use product source. The test links under both `--icf=safe` and `--icf=all`, requiring distinct function addresses **and** separate unwind names for every pair.

| Identical machine code, differing EHABI input | Original LLD | Repaired LLD, Safe | v2, Safe | v2, All |
|---|---|---|---|---|
| Equal extab bytes, different `R_ARM_TARGET2` typeinfo target | Folded | Retained | Retained | Retained |
| Equal payload, different personality target | Folded | Retained | Retained | Retained |
| Different LSDA payload bytes | Folded | Retained | Retained | Retained |
| Nonzero implicit addend to extab | Folded | Retained | Retained | Retained |
| `SHT_RELA` exidx relocations | Folded | Retained | Retained | Retained |

The new lit file passed **1/1** independently, with all **5/5** negative cases under each v2 ICF mode. The old linker folding all five confirms the controls can detect the pre-fix behavior. [Per-pair results](negative-cases.csv) include the repaired and original controls. R3's positive identical-extab fold and non-ARM boundary lit tests remain in the full suite.

## QEMU ARM exception behavior

The self-written [C++ probe](runtime/ehabi_icf_probe.cpp) and separate [C callback](runtime/callback.c) were compiled once by the saved Tizen Clang 22.1.8 for ARMv7l Thumb-2, `-Os -fexceptions -ffunction-sections -fdata-sections`, using the same two object hashes for all three links. The captured Clang final-link argv was replayed with only the LLD executable changed; every link used `--icf=safe`. The original link was repeated and reproduced its ELF SHA-256 exactly before comparison. The QEMU user-mode run used `cortex-a9` and the saved target loader/libc. Those two hashes, along with libstdc++ and libgcc_s, match the separately saved Baseline rootfs copies. QEMU, object and loader hashes are in [runtime identities](runtime-identities.json); the full link argv and loader diagnostics remain local.

| Case | Original LLD 22.1.8 | Repaired LLD | v2 LLD |
|---|---|---|---|
| Catches with different typeinfo | **FAIL:** `CATCH=11,11`, exit 89 | PASS: `CATCH=11,22`, exit 0 | PASS: `CATCH=11,22`, exit 0 |
| Identical catch behavior | `SAME=33,33` | `SAME=33,33` | `SAME=33,33` |
| Throw through separate C callback | `CALLBACK=44` | `CALLBACK=44` | `CALLBACK=44` |
| `std::terminate` path | `TERMINATE=86`, exit 86 | same | same |
| `pthread_cancel` forced unwind and C++ destructor | `CANCEL=1,1`, exit 0 | same | same |

The original linker placed `catch_int` and `catch_long` at the same address; repaired and v2 gave them distinct addresses. The `same_a`/`same_b` equal-unwind pair folded under original and v2, while the repaired linker kept it separate. [Address results](fold-addresses.csv) and [runtime results](runtime-results.csv) preserve the per-link and per-case observations. The original catch failure is an intended positive control, not a new v2 regression. The synthetic executable sizes were 13,276 / 13,452 / 13,420 B (original/repaired/v2); these numbers are not package or image benefits.

## Scope and next gate

The local prototype now has a standard LLD regression pass, five discriminating negative cases, and bounded QEMU functional evidence for the failure mode. QEMU success does not establish target-device exception behavior, ABI compatibility of a real package, or image safety. Component-level verification can proceed with an exact R0 package baseline, ABI/EHABI checks and real exception paths; product adoption still needs an ARM device and corrected-image validation. No formal patch submission or B-group GBS work was performed.
