# O1 — preserve `DT_NEEDED` order for shared libgcc helpers

**Status: PASS for saved exact-input relink; evidence E3.** This is an offline link-order result, not a new package build or runtime compatibility approval.

## Result

The [audit](audit_needed_order.py) read the previously saved D6 R0/R1 outputs for all 157 GStreamer 1.24.11 payload ELF. Every R0's actual SHA-256 matched its original linked output: **157/157 exact, 0 excluded**. D6 R1 had inserted `--push-state --as-needed -lgcc_s --pop-state` immediately before the Clang driver's first `-lgcc`, after the package library list. The ordered `DT_NEEDED` sequence and its set were **identical in R0 and R1 for 157/157 ELF**. Per-target sequences, output hashes and exclusion flags are in [CSV](needed-order-157.csv).

This late injection preserved the existing library order while retaining the D6b size and binding effect. R1 `.text`, PT_LOAD file bytes and helper import counts equal the independently built D6b RPM payload in **157/157** targets. Across the 157 unstripped D6 relinks, `.text` changed **−137,584 B**, PT_LOAD file bytes **−121,828 B**, and dynamic helper imports **278 → 632**. The D6b RPM payload showed the same `.text` and PT_LOAD totals; its 13 compressed runtime RPMs decreased **17,556 B**. These experiments cannot be summed. D6b's early `LDFLAGS` insertion, in contrast, moved `libgcc_s.so.1` to the first `DT_NEEDED` position in 157/157 ELF; its dependency **set** was unchanged. No O1 Candidate was newly linked because the already saved R1 satisfied the R0 and order gates.

The `raise@GLIBC_2.4` import removal in 108 ELF remains the PM-reviewed shared-handler behavior, not a difference created by this order audit. The late injection avoids the additional dependency-order change, but PLT call overhead, zero-divisor runtime paths and target-device symbol resolution remain untested.

## Injection options

| Scope / mechanism | Likely placement | Advantage | Limitation / evidence needed |
|---|---|---|---|
| Package-level Meson `LDFLAGS` / `add_project_link_arguments` | Before ordinary library list in the observed 157 package links | Small spec change; D6b proved full RPM build | Reorders `DT_NEEDED` as measured; cannot use as an order-preserving implementation. |
| Package-level target dependency or target-specific link input near final libraries | Meson-dependent | Can avoid global toolchain change | Must prove generated Clang and actual LLD argv for every target; Meson ordering is not assumed, and 157 targets need coverage. No package-level proof yet. |
| Package-scoped linker wrapper selected with Clang linker-path option | At actual LLD invocation, before first driver `-lgcc` | Can reproduce D6 R1 placement without changing Clang source | Extra executable in trusted build root; requires exact argv logging, wrapper identity, error propagation and isolation review. Not implemented. |
| Clang configuration file or RPM spec macro carrying `-Wl,...` | Typically early driver arguments, as in D6b | Easy to turn on per package | Does not guarantee placement after libraries; by itself does not solve the measured order change. |
| Guarded Clang driver change to runtime library emission | Immediately before driver-added `-lgcc` | Direct, testable placement across build systems | **Requires Clang driver source/package change**, option policy, ARM-only guard and standard regression. Outside this batch. |

The recommended next engineering gate is a package-scoped, auditable late-injection prototype in an isolated test build, followed by actual linker argv and `DT_NEEDED`-order checks. Do not replace D6b's measured RPM result with D6 R1's unstripped file-byte number, and do not infer PSS from either.
