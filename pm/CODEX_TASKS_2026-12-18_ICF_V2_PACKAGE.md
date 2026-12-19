# I-1: EHABI-aware ICF v2 — dali3-adaptor package build A/B (target: finish 2026-12-18)

## Background (PM-verified)

- Patches: `patches/03-safe-icf-default-96bcbbe6.patch` → `04-ehabi-icf-correctness.patch`
  → `05-ehabi-icf-v2.patch` → `05b-ehabi-icf-v2-negative-lit.patch` (Tizen LLVM order).
- Done so far (E4, no package build): O2 relink of 169 inputs
  (`experiments/ehabi_icf_v2_2026_12_11/`): Dali3 v2 keeps 98.95% of the original ICF
  `.text` saving (−119,104 B vs −120,364 B; repaired-only 60.5%); input-level audit
  3,167/3,167 SAME; H1: `check-lld` 2,560 pass / 0 fail, 5/5 negative lit, QEMU C++ probe
  (`runtime/ehabi_icf_probe.cpp`) correct for v2, wrong catch for the original linker.
- All 10 Dali3 inputs of O2 come from one source package, **dali3-adaptor**
  (`platform/core/uifw/dali-adaptor`); largest folds: `libdali3-adaptor.so.3.0.0`
  (v2 `.text` −70,336 B), `libdali3-adaptor-gles.so` (−26,076), `-vulkan.so` (−21,004).
- Open gates named in O2/H1: representative package build under the corrected linker,
  ABI/security comparison, package-built exception behavior. This task closes the first two
  and re-checks exception behavior with the exact injected binary. No device.

## Snapshot and Baseline rule

Use Unified `20261214.135307` / Base `20261214.053108` (already partly frozen in the local
repo from G-3..G-9). Baseline must be byte-identical to the published dali3-adaptor RPMs of
that snapshot; provenance = captured linker execve + LLD SHA (expected stock
`f31dd87b…` for the target LLD).

## Steps

0. **Stock LLD identity (read-only).** Identify the RPM + SRPM + VCS that provide the stock
   target LLD used in GBS (`/emul/usr/bin/lld`, SHA `f31dd87b…`) in Base `20261214.053108`.
   From that source decide, per patch 03/04/05/05b, whether it is already present
   (grep `Driver.cpp` ICF default, `ICF.cpp` extab comparison). Record the result as a
   table. If the source cannot be identified → STOP.
1. **Inputs.** Extend and freeze the local repo with the dali3-adaptor build closure
   (read-only from the two snapshots; URL + SHA).
2. **In parallel:**
   a. **Baseline build** of dali3-adaptor, unmodified, 1 build. Gate: every ELF in the
      runtime RPMs byte-identical to the published RPMs; capture all final-link argv and the
      linker execve. One environment fix before `%build`; mismatch → list and STOP.
      Keep the build tree (objects + response files) for step 3.
   b. **Local LLD builds on the host** from the step-0 source: x86-64, fully static
      (so it runs inside the GBS build root without extra libraries), same version and as
      close to the stock CMake options as the spec shows.
      - `L0` = stock source, no patches.
      - `L2` = stock source + the missing patches among 03/04/05/05b, in that order
        (incremental rebuild of the `lld` target in the same tree).
      Run `check-lld` for `L2` only if time permits; H1 already passed it on the same
      patch stack.
3. **Equivalence gate (no package build).** Replay the captured Baseline final links for all
   dali3-adaptor ELFs with `L0` only swapped in. Gate: 100% byte-identical to Baseline.
   This proves our build of LLD behaves exactly like the stock one. Fail → STOP.
4. **Candidate build**, 1 build. Spec-only change: ship `L2` as an extra Source and add
   `--ld-path=<that file>` to LDFLAGS so every final link uses it. Argv audit: compile argv
   identical; link argv differ only in the linker path; link count equal to Baseline;
   every final link executed `L2` (execve trace).
5. **Checks.**
   - Size A/B per ELF and total (ELF, `.text`, `.ARM.exidx`, `.ARM.extab`, PT_LOAD file
     bytes) and runtime RPM delta.
   - Fold audit with `experiments/ehabi_icf_v2_2026_12_11/audit_v2.py` on the
     Candidate: every selected/removed pair `SAME`; `DIFFERENT=0`; `UNPARSEABLE=0`; all
     unwind tables parse. Report fold counts vs O2.
   - Strict ABI (SONAME, DT_NEEDED order, version needs, exported symbols and their
     versions, RPM Requires/Provides, RELRO/BIND_NOW/NX/TEXTREL); strong undefined 100%
     resolvable from the snapshot.
   - QEMU 8.2.2 private binary, both arms, 2 repeats: `dlopen(RTLD_NOW)` of every
     dali3-adaptor DSO in dependency order (exits 0, no unresolved symbol).
   - Exception check with the exact injected binary: relink the H1 probe
     (`runtime/ehabi_icf_probe.cpp`, `callback.c`, same objects) with `L2` and run it in
     QEMU; expected `CATCH=11,22`, `SAME=33,33`, `CALLBACK=44`, `TERMINATE=86`,
     `CANCEL=1,1`.
   - No GL/display run (needs a device); mark component rendering NOT_TESTED.

## Interpretation (pre-decided)

- If step 0 shows stock already defaults to Safe ICF without the EHABI fix, Candidate vs
  Baseline = "fix the shipped bug": expect a small size change and a correctness gain;
  also report the Baseline's own fold audit (count `DIFFERENT` pairs in the shipped
  binaries) — that is a product defect finding.
- If stock has no ICF default, Candidate vs Baseline = "Safe ICF + v2" saving.

## Time rules (finish today)

Start 2a and 2b at once. Single blocking wait per build. No re-runs except the one allowed
environment fix. If the Baseline gate fails, stop and report — no investigation beyond
listing differing ELFs/sections.

Output: `experiments/icf_v2_package_2026_12_18/`; commit + push after steps 0, 3, 4, 5;
no binaries in git (manifests, SHA, summaries only); report ≤ 15 lines.

---

## PM update after T2 (2026-12-18, `ad4f98f`) — supersedes step 0 and parts of steps 2–4

Step 0 is DONE (T2). Facts:
- Official Base `20261214.053108` LLD has none of 03/04/05/05b: **ICF is off by default**.
  Shipped packages therefore do not carry the EHABI misfold (unless a package passes `--icf`
  explicitly); the ICF saving is not in the official toolchain yet.
- The linker that actually runs in GBS is the **accelerated x86 `/emul/usr/bin/lld`**
  (`95c7d1da…`, from `clang-accel-x86_64-armv7l-0.4-1.2`, copied from host
  `llvm-22.1.8-1.8.x86_64`; same source tarball and the same 4 packaging patches as the ARM
  `llvm-22.1.8-1.7`). `f31dd87b…` is the ARM `/usr/bin/lld`, not the executing binary.

Changes to the plan:
- Step 2b: build L0/L2 as x86-64 static LLD from `llvm-22.1.8-1.8.src.rpm` with its 4 packaging
  patches applied in spec order. L2 = L0 + 03 + 04 + 05 + 05b.
- Step 3 gate unchanged (replay Baseline links with L0 → byte-identical). Also confirm the
  Baseline execve trace shows `/emul/usr/bin/lld` `95c7d1da…` for every final link.
- New optional step 3b (relink only, no package build): replay Baseline links with
  L1 = L0 + 03 only (Safe ICF default, no EHABI fix) and run `audit_v2.py`; report the
  number of DIFFERENT pairs. This shows at package level why 03 must ship with 04/05.
- Interpretation: Baseline has no ICF, so Candidate vs Baseline = the full "Safe ICF + v2"
  saving for dali3-adaptor.

---

## PM audit of I-1 Baseline (`148b0bc`) and I-1b

Baseline gate FAIL: 9/10 runtime ELF byte-identical to the published RPMs; only
`libdali3-adaptor.so.3.0.0` differs (.text, .rodata, .data, .data.rel.ro, .gnu_debuglink).
All 14 final links ran the accel LLD `95c7d1da…`; no explicit `--icf`. 7 link outputs were not
preserved. Inputs: 459/459 dependency NVRs match the official build log.

PM reading: 9/10 identical (same toolchain, same deps) makes an environment mismatch unlikely;
a difference confined to one large DSO points to build nondeterminism in that DSO's inputs
(generated sources such as embedded shader strings, timestamps, paths, or unordered
generation). This must be shown, not assumed.

### I-1b steps

1. **Explain the one reproducibility difference (read-only, no build, ≤ 1 h).** Compare published and
   Baseline `libdali3-adaptor.so.3.0.0`: per-section sizes; using the published
   `dali3-adaptor-debuginfo` RPM (same snapshot, read-only download) and the Baseline
   debug info, list which functions/data differ and which source or object files
   they come from (reproducible-build analysis). Classify the cause:
   - **A. build nondeterminism** (generated content, timestamps, build paths, ordering) —
     show the generator/source and why it varies;
   - **B. input difference** (header/library version, macro, flag) — show it;
   - **C. link-order/linker difference** — show it.
   Stop and report if B or C.
2. **If A: switch to an object-identical relink A/B** (PM decision: for a linker-only change,
   attribution needs both arms to link identical objects with identical argv; that is
   stronger than package-to-package). Rebuild the Baseline once with the GBS build root kept
   (no cleanup) and linker-invocation logging on, so that all 14 final links have their full input
   closure preserved. Gates:
   - the 9 other ELF again byte-identical to published (environment check);
   - L0 replay of all 14 final links byte-identical to this Baseline's own outputs.
   Then relink the same 14 links with L2 (Candidate) and, optionally, L1 (03 only).
3. **Checks on the relinked outputs** (same as original step 5): size A/B per ELF and total
   (ELF, .text, .ARM.exidx, .ARM.extab, PT_LOAD file bytes); runtime RPM delta computed by
   repacking the Baseline RPM payload with the Candidate ELFs (stripped exactly as the spec
   strips, same compression), or NOT_TESTED if that is not reproducible; `audit_v2.py`
   (DIFFERENT=0, UNPARSEABLE=0) for L2, and the DIFFERENT count for L1; strict ABI; QEMU
   `dlopen(RTLD_NOW)` of every DSO, both arms, 2 repeats; H1 exception-handling test program (`runtime/ehabi_icf_probe.cpp`) rebuilt with L2.
4. Resume the L0/L1/L2 host LLD build (interrupted at 1869/2205) in the same tree.

Output: append to `experiments/icf_v2_package_2026_12_18/`; commit after steps 1, 2, 3.
