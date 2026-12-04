# Safe ICF ARM EHABI fold-group audit (LWE common-impl, read-only)

Date: 2026-12-03. Read-only static audit for REVIEW V6. No device, build or relink.

Inputs (matched Baseline 1247737 vs Safe ICF 1246356):
- Baseline ELF: /home/linhao/lss/LLD_Optimization/experiments/quickbuild_image_validation/matched_baseline_1247737/samples/baseline/17477-liblightweight-web-engine.common-impl.so (SHA-256 82fc3cd6ba1f7b2d...)
- ICF ELF: /home/linhao/lss/LLD_Optimization/experiments/quickbuild_image_validation/matched_baseline_1247737/samples/icf/17477-liblightweight-web-engine.common-impl.so (SHA-256 71a689f40848f6a5...)
- Fold groups: /home/linhao/lss/LLD_Optimization/experiments/quickbuild_image_validation/matched_baseline_1247737/icf-lwe-folded-symbol-groups.csv (994 groups, 6,863 names)
- ICF debuginfo (PLT/symbol lookups only): /home/linhao/lss/LLD_Optimization/experiments/quickbuild_image_validation/matched_baseline_1247737/debug/icf-liblightweight-web-engine.common-impl.so.debug

Replay:
    cd /home/linhao/lss/LLD_Optimization/experiments/quickbuild_image_validation/matched_baseline_1247737
    python3 -I /home/linhao/lss/LLD_Image_Check/results/2026-12-03-safe-icf-ehabi-fold-audit/icf_ehabi_audit.py samples/baseline/17477-liblightweight-web-engine.common-impl.so icf-lwe-folded-symbol-groups.csv /home/linhao/lss/LLD_Image_Check/results/2026-12-03-safe-icf-ehabi-fold-audit/icf-ehabi-groups.csv
    python3 -I /home/linhao/lss/LLD_Image_Check/results/2026-12-03-safe-icf-ehabi-fold-audit/icf_ehabi_survivor.py samples/baseline/17477-liblightweight-web-engine.common-impl.so samples/icf/17477-liblightweight-web-engine.common-impl.so icf-lwe-folded-symbol-groups.csv /home/linhao/lss/LLD_Image_Check/results/2026-12-03-safe-icf-ehabi-fold-audit/icf-ehabi-groups.csv /home/linhao/lss/LLD_Image_Check/results/2026-12-03-safe-icf-ehabi-fold-audit/icf-ehabi-survivors.csv

Method:
- For each Baseline member, the audit finds the covering .ARM.exidx entry; adjacent identical entries may already be merged by LLD.
- It then computes a semantic signature:
  - CANTUNWIND; or
  - inline unwind opcodes; or
  - .ARM.extab with the resolved personality routine, unwind opcodes and parsed LSDA (call sites, action chains, catch type-table GOT slots).

Results:
- 994 groups: 959 have identical member signatures; 35 differ.
- 184 groups contain generic-personality (LSDA-capable) extab members. None of them differ, so no wrong-catch folding was found.
- Of the 35 differing groups, all mix CANTUNWIND with unwindable entries:
  - 10 keep an unwindable survivor;
  - 22 keep a CANTUNWIND survivor on leaf code with no BL/BLX;
  - 3 keep a CANTUNWIND survivor on code with one call. The callees are memmove@GLIBC_2.4 (2 groups) and __aeabi_uidivmod (1 group), neither of which throws a C++ exception.
- Conclusion: no practical EHABI regression was found in LWE.

Source basis (LLVM 22.1.8):
- lld/ELF/ICF.cpp:465-476 excludes LSDA-bearing functions via .eh_frame FDEs only.
- ICF.cpp:316-334 (equalsConstant) compares flags, size, content and relocations only.
- ICF.cpp:174 skips SHF_LINK_ORDER (.ARM.exidx) sections as ICF candidates.
- ICF.cpp:551 marks the dependents of folded sections dead.
- In short, ARM EHABI unwind and LSDA data are not part of ICF equality.

Limits:
- The Thumb call detection is a simple encoding scan.
- Only one DSO was audited. Image-wide status is UNKNOWN.
