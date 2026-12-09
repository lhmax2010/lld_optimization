# GStreamer Core linker-only visibility A/B — no gain

**Scope:** Tizen headed ARMv7l GStreamer 1.24.11-42 Baseline objects from the [matched 409/409-NEVR GBS build](../thinlto_gstreamer_product/REPORT.md). This is a linker-only diagnostic, not a rebuilt RPM or a TV product result. No ThinLTO, RELR, ICF or other new flag was introduced.

The saved complete Baseline Core link `execve` record (SHA-256 `2ce4db637b12e16d6acc3ae39026d354df8e3a1f5731c202396202281b3368bb`) was replayed against a read-only projection of the existing build root. The Baseline changed only `-o` to an isolated output path. The Candidate additionally inserted **one** option, `--exclude-libs=ALL`, in the actual `/emul/usr/bin/ld.lld` argv. The LLD binary SHA-256 was `16ca0f9ba691a4cd96e61bed60b3655dad146293b89a58778b61a6f58bf8309d`. The original link already had `--as-needed` and `--gc-sections`.

| GStreamer Core metric | Original | Baseline replay | Candidate | Candidate delta |
|---|---:|---:|---:|---:|
| ELF bytes | 3,727,220 | 3,727,220 | 3,727,220 | 0 |
| `.text` bytes | 550,516 | 550,516 | 550,516 | 0 |
| `.dynsym` bytes | 39,168 | 39,168 | 39,168 | 0 |
| `.dynstr` bytes | 57,924 | 57,924 | 57,924 | 0 |
| `.rel.dyn` bytes | 16,016 | 16,016 | 16,016 | 0 |
| PT_LOAD file bytes, summed | 909,508 | 909,508 | 909,508 | 0 |
| ELF SHA-256 | `cfa1e0ee37c256614b41909348fd9c3f84228c830586f0d83826055f310f0038` | same | same | byte-identical |
| RPM bytes | existing RPM | NOT_TESTED | NOT_TESTED | UNKNOWN |

The only explicit `.a` in this Core link is `libgstprintf.a`. It has seven globally defined archive symbols, none of which appears in this DSO's dynamic symbol table. Thus the new option had no symbol to hide in this specific link. Exact ELF identity also confirms unchanged SONAME, DT_NEEDED, exports, sections, PT_LOAD/RELRO, ABI and static security attributes for this target. **Functional, plugin and runtime testing was not performed**; no runtime or RPM gain is claimed.

Result: **BUILD/RELINK PASS; ABI/SECURITY STATIC PASS by byte identity; SIZE NO GAIN; RUNTIME NOT_TESTED; PROMOTION NO-GO for this Core link.** Do not widen this setting merely to seek a positive number; other GStreamer DSOs need their own static-archive/export evidence before any candidate.

Raw output ELF, full argv, stdout/stderr and source build root remain in the local workspace. The published [replay script](run.py) and [hash summary](results.json) contain no product-private input. Reproduce by running the script against the existing matching Baseline build root, then compare outputs with `sha256sum`, `readelf -SW`, `readelf -lW`, `readelf --dyn-syms -W` and `nm -g --defined-only` on the archive.
