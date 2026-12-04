# EFL adaptation feasibility

**Status: BLOCKED.** This is the retained EFL evidence from the earlier Tizen ARMv7l feasibility investigation. The reference inventory records EFL **1.25.1-0**, a Meson package specification, and **76 shared objects and modules**. These observations describe the reference inventory. EFL was not built or measured by the FFmpeg PoC.

| Representative library | .text bytes | Defined dynamic functions |
| --- | ---: | ---: |
| Elementary | 1,726,256 | 4,555 |
| Evas | 999,552 | 1,790 |
| Eina | 210,152 | 810 |
| Ecore | 197,476 | 414 |

Elementary depends on Evas, Ecore, Edje and Wayland-related libraries. Runtime-loaded modules also need their own identity and closure evidence. The feasibility investigation lacked the matching target source, reproducible GBS dependencies and permissions required to start a target build. There is no EFL Orderfile, RPM, rendering or device performance result in this delivery.

The minimal adaptation is a selected library with an approved, reproducible ARMv7l GBS build. Admission requires a matched Meson compilation database and translation units, ET_REL and linker Map evidence, the matching ARM compiler-rt runtime for Temporal collection, and a functional rendering oracle. Keep runtime-loaded module identities separate until their build and loading evidence is available.
