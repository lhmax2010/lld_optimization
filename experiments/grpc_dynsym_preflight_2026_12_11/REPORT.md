# gRPC dynamic-symbol preflight — Baseline 1247737

**Preflight: PARTIAL (E3 ELF identity and symbol tables; E2 binding/size model). GBS admission: BLOCKED. Candidate: NO-GO until the four G-2 gates are demonstrated.** No RPM was rebuilt. This is static evidence from the saved headed ARMv7l Baseline image and a later public source reference, not a measured size or memory improvement.

## 1. Frozen image scope and gRPC composition

The saved Baseline 1247737 inventory contains **2,837** primary ELF paths. Its existing extracted rootfs supplied **23** `/usr/lib` ELF files owned by `libgrpc.armv7l 1.76.0-0`; this preflight rehashed all 23 against the saved inventory (**23/23 exact**). They total **24,201,620 ELF bytes**. The complete per-library SONAME, ordered `DT_NEEDED`, file size, dynamic sections, export counts and namespace proxy are in [grpc-elf-census.csv](grpc-elf-census.csv). The package also provides `libgpr`, `libaddress_sorting`, eleven `libupb*`/UTF8 libraries and the gRPC C/C++ libraries; an older private gRPC 1.27 copy belongs to a different application package and is not included in these 23.

| Library | `.dynsym` B | `.dynstr` B | `.gnu.hash` B | Export entries | Modeled used exports |
|---|---:|---:|---:|---:|---:|
| `libgrpc.so.51.0.0` | 398,224 | 3,592,789 | 186,284 | 24,147 | 232 |
| `libgrpc_unsecure.so.51.0.0` | 274,272 | 2,733,297 | 115,928 | 16,629 | 123 |
| `libgrpc_authorization_provider.so.1.76.0` | 126,496 | 954,000 | 53,560 | 7,432 | 0 |
| **All 23** | **950,160** | **8,036,030** | **411,268** | **55,975** | See per-library CSV |

The 23 libraries also have 118,760 B of `.gnu.version` and 4,240 B of `.gnu.version_r`; `.gnu.version_d` is absent. These are not a single 9.4 MB removable block. The `libgrpc` `.dynsym` + `.dynstr` alone is 3,991,013 B, consistent with the earlier hotspot scale. Namespace classification is a mangled-name **proxy**, not a declaration audit: 1,173 C `grpc_`/`gpr_`, 4,980 `grpc::`, 22,199 `grpc_core::`, 6,887 `absl::`, 343 `upb_`, 244 protobuf, 7,978 `std::` template and 12,171 other export entries, counting repeated names in different ELF separately.

There are **90** independent `libabsl_*` ELF and **2** `libprotobuf*` ELF in the same inventory. `libgrpc.so` directly lists numerous `libabsl_*` in `DT_NEEDED`. The saved gRPC build log and the public reference spec both request `gRPC_ABSL_PROVIDER=package`. Consequently, abseil is at least partly a dynamic dependency; the 6,887 abseil-named export entries in gRPC are not proof of static archive origin. `--exclude-libs=<archive>` is **not justified** without the actual link argv/map and archive-member evidence. [The public reference SRPM](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified/tizen-unified_20261203.225642/repos/standard/source/grpc-1.76.0-0.src.rpm) has the same NEVR but belongs to a **later, different** Unified snapshot and is not admitted as the original build input.

## 2. Consumers, binding and dynamic lookup

Across the image inventory, exactly **one** non-gRPC ELF directly names a current gRPC 1.76 SONAME in `DT_NEEDED`; it has **43** same-name undefined symbols. A breadth-first `DT_NEEDED` model over that consumer and the 23 gRPC libraries yields **1,049** intra-package and external symbol-reference rows. [consumer-bindings.csv](consumer-bindings.csv) records the modeled provider and scope ambiguity; [library-usage.csv](library-usage.csv) gives the unique modeled exports per library. This is **not** a verified runtime binding result: versioned lookup, `dlopen` scope, preload/interposition and the exact loader search graph are not fully modeled.

An inventory-wide undefined-symbol census found **14** non-package ELF with names also exported by current gRPC, including the one direct consumer. The other **13** lack a direct current-gRPC `DT_NEEDED`; most contain the separate older gRPC copy, so same spelling alone does not establish a binding. They are listed in [possible-consumers.csv](possible-consumers.csv) and require owner/runtime scope confirmation. [provider-collisions.csv](provider-collisions.csv) records **203** gRPC-versus-independent-abseil/protobuf provider pairs covering **99** unique symbol names in **33** independent libraries. Load order and symbol-version effects can change which definition wins; no aggressive hiding is safe on the present model.

The provisional hidden-name set was compared with `.rodata` printable strings, and `dlopen`/`dlsym`/`dlvsym` dynamic imports were checked in the 23 gRPC ELF plus the 14 possible consumers. The bounded scan found **0** imports or exact hidden-name string matches ([risk CSV](dynamic-lookup-risks.csv)). This means **not found in that scope**, not that dynamic lookup is absent in plugins, scripts, SDK users or future deployments. The exact loader binding and external consumer surface remain **UNKNOWN**.

## 3. Mechanism, provisional allowlist and static estimate

Mechanism **B, an anonymous version script**, is the conditional candidate. It can localize a frozen set of ELF symbol names at link time without changing compilation. Mechanism A (`--exclude-libs`) lacks archive provenance; A+B has no current basis. A CMake-wide link-flag [spec draft](candidate-spec-draft.diff) applies with zero fuzz to the later public spec, but its target scope and map path are unresolved. It was **not applied**. The [provisional whitelist](provisional-whitelist.txt) contains **4,714 unique raw names**: all modeled used names plus broad C `grpc_`/`gpr_`, `grpc::` and `upb_` export proxies. [Provisional hidden names](provisional-hidden.txt) number **24,889 unique names** across the package. Header-to-mangled-symbol coverage, particularly public C++ virtual methods, typeinfo, template instantiations and SDK-facing abseil types, is **UNKNOWN**. The public reference archive has 237 headers under `include/grpc/` and `include/grpcpp/`; the exact target snapshot's headers and patches are not locally frozen.

The [per-library estimate](static-estimate.csv) assumes every provisional hidden entry is removed. It projects **787,648 B** from `.dynsym` entries (16 B each) and **196,912 B** from a four-byte-per-entry `.gnu.hash` chain proxy, totaling **984,560 B** in those two tables. The sum of hidden spelling lengths, capped by each current `.dynstr`, is **7,406,941 B** as a very loose string-table ceiling; actual tail merging, shared strings, hash rebuilds, alignment and new map metadata can make final ELF savings much smaller. These figures are **conditional static estimates**, not a candidate ELF measurement or a safe lower bound. `.text`, ABI and runtime effects cannot be assigned numeric benefits. The 200 KB numerical threshold is met under this *unapproved* whitelist, but the threshold does not override the ABI and lookup gates.

## 4. Source, build and resource conditions

[G-0 evidence](G0_CHECK.md) records 182 GiB free NVMe and 17.94 GiB MemAvailable, both above their minima, and GBS 2.1.1 with saved Base `20261203.022926`/Unified `20261203.094314` isolation configuration. The exact gRPC SRPM/spec for that Unified snapshot and a gRPC dependency root with **158/158** verified NEVR/content identities are **missing or unverified**. The saved public gRPC build log has SHA-256 `34645cb3a72935d6cd3ea0f75954c6a0f0feaaf0f03f8e07d6f835ea681b2ca6`; it records Clang C/C++ configuration, `gRPC_ABSL_PROVIDER=package`, **440 C plus 1,404 C++** object-build lines and RPM writing near 1,179 seconds with `make -j8` on another machine. It does **not** preserve a final execve/linker argv or prove the exact LLD binary. A reliable `-j1` duration and process-tree peak RSS are **UNKNOWN**; the evidence does not justify overriding the default `--threads=1`, `_smp_mflags -j1` policy. The [GBS execution gates](GBS_PLAN.md) remain prepared for a matched source/dependency environment.

## 5. G-2 release decision

| Gate | Result |
|---|---|
| Link-only mechanism and target scope | Version-script design is link-only, but the actual target link argv and CMake-wide flag scope are **UNKNOWN**. |
| 100% of used exports and public API | Modeled direct/intra-package names are in the provisional list; the 13 possible consumers, full public C++ ABI and external SDK surface are **NOT VERIFIED**. **Not met.** |
| No lookup of a would-be hidden name | No match found in the bounded 37-ELF import/`.rodata` scan; external and runtime scopes remain **UNKNOWN**. |
| Static ELF reduction ≥200 KB | Conditional table estimate exceeds 200 KB; final ELF reduction is **NOT MEASURED**, and the whitelist is not approved. |

**NO-GO for Candidate now.** G-0 already blocks Baseline GBS, and G-2's public-interface/consumer requirement is not demonstrated. Do not convert this estimate into an RPM, image or PSS gain. Minimum unblocking evidence: exact Toolchain-snapshot SRPM/spec and 158-dependency manifest; Baseline final link argv/map and binary identity; an owner-reviewed public ABI list including C++/SDK exports; resolved collision and dynamic-lookup cases; then repeat the size estimate on that frozen whitelist. The gRPC owner must answer whether plugins or SDK clients use internal names via `dlsym` and whether abseil-named exports are contractual.

### Evidence commands and interpretation

```text
sha256sum <saved-rootfs>/usr/lib/libgrpc*.so*            # compare primary ELF with saved inventory
readelf -W -d -S --dyn-syms <one-grpc-ELF>              # SONAME, NEEDED, sections, exports
python3 analyze.py --rootfs <saved-rootfs> --inventory <saved-inventory.csv> --output <local-scratch>
python3 -B check_interposition.py --rootfs <saved-rootfs> --inventory <saved-inventory.csv> --bindings <local-scratch>/consumer-bindings.csv --output <local-scratch>
```

Scripts use only the supplied image inventory and rootfs, and keep full local logs outside the public repository. The binding traversal is a **model**, not an assertion of the target loader's effective runtime scope. The provisional whitelist does not cover every possible same-name consumer; this deliberately blocks G-2 instead of silently treating a conservative estimate as validated ABI.

### Gate interpretation

The GBS addendum overrides the original “no build” sentence, but explicitly requires stopping GBS when any G-0 input is missing. A later public SRPM of the same NEVR cannot replace the exact snapshot payload for a single-variable experiment. We therefore completed offline steps 1–5 and left both GBS variants unbuilt. The instruction to push sanitized research results is treated as the permitted exception to “no external upload”; no source payload, RPM, raw log, credential or internal host path is committed.

### Weekly progress text

对匹配 RPi4 镜像中的 23 个 gRPC ELF 完成动态符号与依赖普查，确认 `.dynsym`、`.dynstr` 和 `.gnu.hash` 合计约 9.40 MB。建立了直接依赖、同名潜在使用者及独立 abseil/protobuf 导出碰撞清单，形成有条件的符号收敛估算。由于精确源码和依赖身份、公开 C++ ABI 覆盖尚未闭合，包级 A/B 保持阻塞，避免将静态估算误报为优化收益。
