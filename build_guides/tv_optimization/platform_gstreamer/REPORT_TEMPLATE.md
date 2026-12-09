# platform_gstreamer — Internal build result (template; UNVALIDATED)

- TV product / image ID and manifest SHA-256: **TO FILL**
- Source commit / archive SHA-256: **TO FILL**
- Baseline/Candidate name and sole variable: **TO FILL**
- Dependency lock SHA-256; actual resolved packages: **TO FILL**
- Clang/LLD/llvm-readelf paths, versions and SHA-256: **TO FILL**
- Full build argv and response files: **TO FILL**
- Bitcode/backend or other mechanism proof: **TO FILL**
- Build exit, wall time, CPU time, peak RSS, disk use: **TO FILL**

| Metric | Baseline | Candidate | Delta | Measurement scope |
|---|---:|---:|---:|---|
| ELF bytes | UNKNOWN | UNKNOWN | UNKNOWN | explicit paired artifacts |
| `.text` bytes | UNKNOWN | UNKNOWN | UNKNOWN | ELF sections |
| `.data.rel.ro` bytes | UNKNOWN | UNKNOWN | UNKNOWN | ELF sections |
| PT_LOAD file bytes | UNKNOWN | UNKNOWN | UNKNOWN | ELF segments |
| RPM bytes | UNKNOWN | UNKNOWN | UNKNOWN | package archives |
| Task latency / CPU | NOT_TESTED | NOT_TESTED | UNKNOWN | fixed real TV workload |
| PSS / Private Dirty | NOT_TESTED | NOT_TESTED | UNKNOWN | actual process mappings |

- ABI / exported symbols / versions / DT_NEEDED: **UNKNOWN**
- EHABI / exception tests: **NOT_TESTED**
- Functional / security / module or plugin tests: **NOT_TESTED**
- Real TV performance and memory: **NOT_TESTED**
- Known confounders, failures and retained raw logs: **TO FILL**
- Decision (GO / CONDITIONAL / NO-GO / BLOCKED): **BLOCKED** until all required gates are evidenced.
- Rollback: restore the exact Baseline package or kernel image via the approved product procedure; preserve both artifact hashes.

Full source, build roots, binaries and logs remain on the internal machine. Only owner-approved selected evidence may be exported using `collect_results.sh`.
