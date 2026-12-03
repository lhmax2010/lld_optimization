# Validator v0b acceptance

> 公开归档版。证据范围见[归档说明](../../../../PUBLIC_ARCHIVE.md)。

| Case | Result | Source | Assertion |
|---|---|---|---|
| v0a-suite | PASS | CORE_SUITE | All six core tests and their replays reran from the retained inputs. |
| v0a-archive | PASS | FROZEN_BASELINE | 14 original manifests, 42 byte-identical outputs, 4 rejection cases. |
| V03-promotion | PASS | REAL_PLUS_NEGATIVE | Local live leaf provenance follows bitcode module hash and exact backend row. |
| V03-phase0 | PASS | REAL_RANGES_DERIVED_PHASES | Native & ThinLTO validate 16/16 bytes. ICF aliases share a single code span. Unknown range invalidates complete ratio. |
| V03-shared-section | PASS | REAL_ELF_DERIVED_SHARED_MAP | Different function addresses in one input section count as one layout unit. |
| V03-inline | PASS | DERIVED_EVENTS | Fully inlined requires an explicit record. Shared range handled by canonical section. |
| V04-classes | PASS | DERIVED_EVENTS_AND_REAL_ABS | COMDAT and archive decisions require explicit records. ELF ABS is direct. |
| V06 | PASS | DERIVED_EVENTS | Parent/helper/fragment associated separately. Names alone stay UNKNOWN. |
| V06-execution | BLOCKED | NO_RETAINED_PAIR | No matching ARM/AArch64 Outliner/MFS toggle or ARM32 rejection log. |
| V04-gc | PASS | DERIVED_LOG_REAL_OBJECT | GC removal classified via explicit log + original section/symbol. Omitted name stays UNKNOWN. |
| V04-link | BLOCKED | NO_RETAINED_PAIR | No paired GC/COMDAT/extraction link with full diagnostic provenance. |
| ICF-import | PASS | DERIVED_ICF_REAL_FINAL_IMPORT | An explicit ICF original section supports the alias. Final UND is observed separately from input/link resolution. |
| V07 | PASS | REAL_ELF_REL_AND_DERIVED_INVALID_CREL | 89 records, 178 relocations, weight 305. Invalid input differs from absent and bitcode. |
| V07-thinlto | BLOCKED | NO_RETAINED_BACKEND_OBJECT | No retained ThinLTO CGProfile backend or real RELA/CREL product sample. |
| V08 | PASS | DERIVED_GRAPH | Canonical pair merging, GC/ICF, zero/self, cross-output vs cross-ISD and UNKNOWN independently exercised. |
| V08-effect | BLOCKED | NO_RETAINED_LINK_RESOLUTION | FFmpeg final glyphs do not prove canonical graph or actual sorter ranks. |
| V10 | PASS | DERIVED_ARGV_LOCKED_SOURCE | BP branch precedence, required profile and conflicts classified. No membership/replay. |
| V10-link | BLOCKED | NO_RETAINED_TEMPORAL_LINK | No observed BP link on the locked fixture. |
| V12 | PASS | REAL_ELF_DERIVED_BRANCH_MODEL | ISD threshold/control and direct branch constraints checked with derived inputs. Read retained .ARM.exidx. |
| V12-link | BLOCKED | NO_RETAINED_RELOCATION_PAIR | No range/interworking paired artifact with exact relocations and final thunk attribution. |
| 受控证据摘要 | — | — | — |
| v0b-replay | PASS | FRESH_CLI | 14 manifests, 70 outputs, two identical replays. |
