# ARM hardware divide: bounded target-ISA check

The existing [GStreamer 1.24.11 object replay](../gstreamer_hwdiv_object/REPORT.md) changed only `-mhwdiv=thumb`: executable sections fell 25,958→25,840 B (−118 B), and 32-bit divide-helper relocations fell 39→0. The original command used ARMv7-A Thumb-2, `-Os`, NEON, `-mtune=cortex-a8` and **softfp**. No floating-point ABI flag changed. There was no linked DSO, RPM or runtime measurement.

An already saved RPi4 `/proc/cpuinfo` record (local SHA-256 `e80312817fa5d1967e49985cbe98807dca1c6a7c5992c57acbb5a5ab26f6acec`) reports `idiva` and `idivt` on four observed ARMv7 cores, implementer `0x41`, part `0xd08`. This is evidence for that prior RPi4 test machine only. It is **not** a fleet-wide CPU contract for every RPi4 image, TV SoC or fallback target. The raw device record is not published.

**Decision:** retain `-mhwdiv=thumb` solely as a package-specific Candidate for a workload whose deployment CPUs all advertise Thumb divide support. Confirm the actual runtime CPU feature set and softfp ABI before enabling; reject the Candidate for any target lacking `idivt`. Do not modify the global ARM ISA baseline, and do not claim CPU or system-size benefit from the object result.
