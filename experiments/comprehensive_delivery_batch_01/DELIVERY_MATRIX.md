# Delivery Matrix — Batch 01

**Research positioning update (2026-12-09):** current optimization builds, experimental images and device figures below belong to the Tizen headed **RPi4 development platform**. TV Tizen is the future target product after its LLD adaptation. TV installation evidence selects representative component families but imposes no current TV-source/config prerequisite and provides no TV optimization benefit. Formal merge and product-default statuses below are unchanged.

The active work excludes `-Oz`, MLGO and Orderfile. Historical `-Oz` evidence remains archived and is not a delivery candidate or Friday headline.

| Work item | Verified local artifact | Formal review | Merged | Scoped enable | Product default | Blocking owner action |
|---|---|---|---|---|---|---|
| Guarded RELR ARM32LE | Six-file `tizen_base` port, independent build/regression and guard test (see Task A result) | Local package prepared; external review **not submitted** | NO | Previous QB experimental image only; no current product authorization | NO | LLD review, loader/OTA/security/functional signoff, matched production conditions; retain explicit opt-out and rollback. |
| ARM EHABI ICF correctness | Independent Parent-based `ICF.cpp` patch; focused 6/6 and full suite 2,559 passed / 624 unsupported / 0 failed | Local package ready; external review **not submitted** | NO | NO | NO | LLD review and real ARM exception regression; verify current representative component folds before Safe ICF default. |
| Safe ICF default policy | Existing experimental downstream patch and matched image evidence; **not included** in correctness patch | Separate proposal remains BLOCKED | NO | Previous QB experimental image only | NO | Current-version EHABI, business, ABI/security and product owner approval. |
| ThinLTO default-off Base support | Current `scm/meta/qb` master clean apply, 16/16 prior macro cases | Locally ready for config owner review; **not submitted** | NO | NO | NO | Config owner reviews worker macros and actual rebuild set; public archive/native and 52 potential opt-outs remain controlled. |
| ThinLTO Unified ARMv7l experiment switch | Separate patch, deliberately not applied with Base support | Draft only | NO | NO | NO | QB owner identifies actual experiment project and package-level `_lto_disable` mechanism; ABI/coverage gates. |
| ThinLTO package experiments | Existing HarfBuzz/RE2/FFmpeg/GStreamer pairs retained. Dali3 controlled GBS pair: bitcode/backend PASS, core ELF −170,408 B, main RPM +31,088 B; saved-ELF audit finds 326 weak exports lost. | Not an integration change | N/A | No new enablement | NO | GStreamer/Dali3 weak exports, HarfBuzz `libgcc_s` binding, public archives and plugin/SDK consumer signoff. |
| RPi4 Kernel DCE | Pinned-spec and DCE-only runner preflight PASS; actual Kernel Baseline/Candidate NOT_TESTED | Research/build handoff only | NO | NO | NO | Resourced-machine build, final config/link argv, `KEEP`/initcall, module/KMI, boot and security gates. |
| HarfBuzz runtime dependency audit | Actual linker diagnostic replay, classifier patch, positive/negative test | CI analyzer patch locally prepared | NO | N/A | N/A | CI owner may add advisory classification; runtime/ABI owner checks GCC_3.5 on target. |
| Binary difference report | Read-only CSV to Markdown tool selftested on two saved datasets | Local engineering tool | NO | Advisory only | N/A | CI owner may publish as nonblocking; it cannot prove causality. |
| ARM ISA / GFM / WPD / LLVM runtimes | GStreamer hardware-divide object −118 B code, one RPi4 `idivt` record only; Dali3 GFM real object +10,760 allocated B; Dali3 WPD input lacks type metadata. | Research only | NO | NO | NO | Fleet SoC/ISA, positive linked GFM case, WPD closed-world/backend, runtime ABI closure. |

**Delivery vocabulary:** “local package prepared” does not mean Gerrit/LLVM/QuickBuild submission. “Experimental image” is not production rollout. No item in this batch is merged to its formal upstream or approved as a product default. Results retain source/package version and measurement conditions.

[Independent formal review handoff](../friday_delivery_2026_12_09/FORMAL_REVIEW_HANDOFF.md) preserves the existing RELR and EHABI ICF patch/test identities without claiming a new regression run or combined build.
