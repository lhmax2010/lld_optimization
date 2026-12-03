# Safe ICF address-significance warning investigation

## Scope and source identity

Read-only analysis of the already published ARMv7l package logs for QuickBuild 1246357 and 1246356, plus exact `nsjail`, `perf`, and `bpftool` runtime/debuginfo RPMs from their respective Unified snapshots. Download URLs, byte counts and SHA-256 are in `debug/*-evidence.json`; the debuginfo files' `.gnu_debuglink` CRCs match their corresponding published ELF files. `icf-warning-evidence.csv` lists every warning and the nearest visible link target; `warning-input-hashes.json` hashes the source logs. No kernel or tool was run.

## What emitted the 31 warnings

| Package | New warnings | Input and creation evidence | Link outputs seen in log |
|---|---:|---|---|
| linux-rpi | 30 | Merged `*-in.o` members of `libbpf.a`, `libpmu-events.a`, `libperf-util.a`, `libperf-ui.a`, `libperf-test.a`, `libsymbol.a`, `libsubcmd.a`, `libperf.a`, `libapi.a`, and `libperf-bench.a`, plus standalone objects. The log shows `LD` steps producing merged objects. | bootstrap and final `bpftool`, `perf`, `resolve_btfids`; repeated links account for repeated warnings. |
| nsjail | 1 | `kafel/src/Makefile` first runs `ld -r` on kafel objects, then `objcopy --localize-symbols` to form `libkafel.o`, and archives it in `libkafel.a`. The published ICF log records those exact commands at lines 425–432, then the final link at line 456 and warning at line 457. | `nsjail` PIE |

The warning says that a `SHT_LLVM_ADDRSIG` section has `sh_link=0` and is **conservatively ignored**. An address-significance section needs a valid symbol-table link to interpret its symbol indices. In the checked-out LLVM 22.1.8 `lld/ELF/Driver.cpp`, `findKeepUniqueSections` marks every symbol in an object with no usable address-significance table as address significant under Safe ICF. This is a safety-preserving fallback that can reduce folding opportunities. The warning string is present in both baseline and ICF packaged ARM `lld` binaries; the baseline did not emit the warning because Safe ICF was not enabled by default. The exact warning-generation source line is not present in the retained local checkout, so its compiled source provenance beyond the packaged RPM/VCS is **UNKNOWN**. The meaning and observed consequence are corroborated by the warning text and exact output symbols below.

## Exact output comparison

| Published ARMv7l output | Baseline | ICF | Interpretation |
|---|---:|---:|---|
| `nsjail` ELF bytes | 411,780 | 411,732 | −48 B |
| `nsjail` `.text` bytes | 138,744 | 138,696 | −48 B |
| `nsjail` new same-address symbol groups among uniquely named functions | 0 | 1 | Group contains two Abseil `LogMessage::operator<<` template instantiations, outside the 64 sampled kafel/policy-related functions. |
| `nsjail` sampled kafel/policy-related new alias groups | 0 | 0 | The malformed addrsig input did not show folding in the inspected function sample. Full archive-member attribution is unavailable after linking. |
| `perf` ELF and debuginfo SHA-256 | same | same | Byte-identical despite repeated warnings; `.text` 2,355,104 B on both sides. |
| `bpftool` ELF bytes | 630,716 | 629,500 | −1,216 B; `.text` 492,028 → 491,348 B (−680 B). |
| `bpftool` new same-address symbol groups among uniquely identified functions | 0 | 5 | No group involves the 321 sampled `libbpf.c`/`libbpf_probes.c` local functions. A `btf.c` wrapper appears in one group, but that file name is not sufficient to assign it to the malformed archive. |

The sample source-level symbol attribution comes from matching `.gnu_debuglink` CRCs and `readelf -Ws` on each published debuginfo RPM. It proves the listed output identity/address observations, but does **not** prove that every section in each merged archive was excluded from ICF. `nsjail-symbol-check.json` and `linux-rpi-tool-symbol-check.json` retain the symbol groups and hashes.

Static ABI/security checks for the three outputs: `nsjail` and `bpftool` preserve DT_NEEDED and exported-symbol signatures; `perf` is byte-identical. All retain GNU_RELRO, non-executable GNU_STACK, no W+X PT_LOAD and no TEXTREL. The `nsjail` Baseline and ICF final link command text is identical after removing log timestamps (SHA-256 `9267457f135d09201acd368e50140badb52af43ba925c1bd282c54731af5ccbe`) and contains no explicit `--icf`; the new default activated the warning. Both package builds succeeded. `nsjail` has no `%check` section in these logs, so no functional/security test result can be claimed.

`linux-kernel-perf` and `linux-kernel-bpftool` RPMs are **not installed** in the headed ARMv7l image manifest used for the P0 image comparison. These warnings are therefore not a direct runtime-memory effect in that headed image. They still matter for build diagnostics and companion tools. `resolve_btfids` is a build helper; the log does not establish its runtime equivalence.

## Risk and action

**Static compatibility risk: low for the inspected outputs; runtime/security risk: UNKNOWN.** The observed behavior is loss of some possible folding, not evidence of a misfold. No ABI or hardening-flag regression was observed in these three published outputs. Do not suppress the warning globally or force `--icf=all`. For future validation, preserve a representative malformed archive member and inspect its section header/symbol table directly, run `nsjail` namespace/seccomp/Smack positive and negative tests on the target, and run `bpftool`/`perf` functionality tests only if those tools are in the deployment scope. Stop promotion if any function or security behavior differs.
