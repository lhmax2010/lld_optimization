# LLVM/LLD Optimization — Batch 01 Executive Delivery Note

**Scope and date:** Tizen ARMv7l/Thumb-2, LLVM/LLD 22.1.8; 8–9 December 2026. The team prepared three separate local review packages and completed bounded diagnostics without starting QuickBuild, connecting a device, rebuilding business RPMs, or changing product defaults.

## Deliverables

1. **Guarded RELR:** ported the six-file change to the current formal `tizen_base` source in an independent tree, built LLD and recorded the standard regression suite. The guard limits automatic packing to compatible ARM32 little-endian shared links and preserves explicit opt-out. This is a local review package, **not a merged change or product approval**.
2. **ARM EHABI/ICF correctness:** separated the unwind-safety fix from Tizen's Safe ICF default-enable policy. The patch adds conservative handling for differing unwind descriptors, `.ARM.extab` and PREL31 start addends. The independent LLD build passed, all six focused ARM/non-ARM tests passed, and the complete standard suite had **2,559 passed, 624 unsupported, zero failed**. Default Safe ICF remains blocked on current-version exception and product gates.
3. **ThinLTO platform mechanism:** refreshed the Base/Unified QuickBuild project-configuration identities, retained default-off support and a separate ARMv7l experimental switch, and carried forward 16/16 local macro checks. No Unified enablement was made. GStreamer and HarfBuzz ABI/runtime-dependency findings are explicit review items.
4. **Engineering evidence:** replayed the actual HarfBuzz final link to explain a new `libgcc_s.so.1` / `GCC_3.5` requirement, added advisory runtime-dependency classification to the QB analyzer, and selftested a nonblocking ELF difference report on saved package and image pairs. Bounded ARM ISA, Global Function Merging and runtime audits yielded stop conditions rather than unsupported savings claims.

## Quantified evidence, with scope

- Earlier matched-source Guarded RELR image comparison: **1,329** additional RELR ELF, **6,783,840 B** less paired ELF content and **6,918,456 B** less relocation section content. The downloadable archive was **117,941 B larger**, and Base environment differences prevent a strict single-variable image-size claim. Earlier RPi4 geocoding target mapping PSS fell from **4,576 to 1,600 KiB (65.03%)**; system PSS was inconclusive.
- Earlier corrected ICF link of **LWE 1.5.11** saved objects: ELF **420,064 B** and `.text` **81,152 B** smaller than ICF-none. This is not a current LWE 1.6.0 or product-image benefit.
- Existing GStreamer 1.24.11 ThinLTO package A/B: **157** paired ELF total **107,556 B** smaller and `.text` **109,360 B** smaller ([attribution 2026-12-10: libgcc helper migration to dynamic imports, not ThinLTO optimization](../lld_libcall_static_binding_prototype_2026_12_10/REPORT.md)), while the main RPM is **3,304 B larger**. One weak `libgstcuda` export disappears; ABI acceptance is blocked pending owner review. Device performance and memory were not measured.

## Application decisions

The **local review packages** are intended for LLD and QB configuration owners. Their external review submission, formal merge, scoped production enablement and product default approval are all **NO** in this batch. Safe ICF default, ThinLTO experiment-wide enablement, compiler runtime replacement and ARM ISA baseline uplift remain **BLOCKED** or **UNKNOWN** where product compatibility evidence is missing. The next actionable decisions are LLD regression/patch review, QB owner validation of actual worker macros and opt-outs, and component-owner ABI/exception review. Product release still requires matched builds and real workload, loader, security, OTA and rollback gates.

See [batch report](REPORT.md), [capability matrix](CAPABILITY_MATRIX.md), [delivery matrix](DELIVERY_MATRIX.md), and task-specific evidence for exact test outcomes and limitations.
