# Tizen LLVM/LLD 轻量化研究 阶段汇报（2026-12-11）

## 中文

**定位：** 本项目处于**研究阶段**：目标是找出所有对 Tizen 轻量化有效的 LLVM/LLD 方法，暂不提交正式评审。TV Tizen 是最终产品，但 TV 镜像尚未完成 LLD 适配，因此全部验证在 **Tizen headed RPi4（ARMv7l）** 上进行。以下数字均为**静态字节**，不等于 PSS 或性能；不同实验的数字不能相加；不代表 TV 产品收益。`-Oz`、MLGO、Orderfile 由其他工作覆盖，不在本报告范围内。

### 一、结论摘要

1. **已证实有效（3 项）：**
   - Guarded RELR：镜像中重定位表 −6.9 MB；
   - 修复 EHABI 后的 Safe ICF：组件 `.text` 最多 −4.2%；
   - **新发现**的"运行库 helper 共享调用"：GStreamer 的 `.text` −1.67%。
2. **已证实无效或不划算（同样是研究成果）：**
   - ThinLTO 不能缩小体积：此前看到的缩小是一个副作用，实际 `.text` 反而 +0.37%；
   - Machine Outliner：ELF 变小但 RPM 变大；
   - Global Function Merging：对象反而变大。
3. **找到并修复了 LLD 的一个真实正确性问题：** 原版 LLD 的 ICF 在 Dali3 中把 77 处异常展开信息不同的函数合并成了一份。修复版在正式分支上回归测试 0 失败，实际组件中的 2,555 处折叠全部审计一致。
4. **通过全镜像数据普查找到新方向：**
   - 动态符号表占镜像 ELF 的 10.1%（64.1 MB）；
   - 异常展开表占 3.6%（22.9 MB）；
   - TFLite、OpenBLAS、gRPC 存在明显的跨库重复代码。

### 二、方法全景

| 方法 | 结论 | 关键数字（静态） | 证据 |
|---|---|---|---|
| Guarded RELR | **有效** | 实验镜像中 1,329 个 ELF 启用；重定位节 −6,918,456 B，配对 ELF −6,783,840 B；压缩下载包 +117,941 B（Base 输入有漂移） | 镜像配对（E3）；正式分支 LLD 回归 2,557 项，0 失败 |
| Safe ICF + EHABI 修复 | **有效（修复后）** | 相对 `--icf=none`：GStreamer ELF −17,264 B；Dali3 ELF −171,056 B（`.text` −4.2%）。修复后保留了原收益的 98.1%（GStreamer）和 60.5%（Dali3） | 169 个链接产物精确复现后重链（E2）；修复后 2,555/2,555 折叠审计一致；原版 77 处错误折叠 |
| **运行库 helper 共享调用（新）** | **有效** | GStreamer 157 个 ELF：`.text` −137,584 B（−1.67%），加载段 −121,828 B（−0.89%）；不新增库依赖，导出符号不变。GBS RPM A/B：13 个运行时 RPM −17,556 B（−0.31%），主 RPM −2,084 B；QEMU 音频管线输出与 Baseline 逐字节一致。全镜像静态上限 735,400 B（594 个 ELF） | 157/157 精确复现后重链（E2）+ 单变量 GBS 包构建（E3，1304/1304 编译参数一致）；`DT_NEEDED` 顺序改变待评审；ARM 性能和 PSS 未测 |
| ARM 硬件除法 | 小，需确认 CPU 范围 | GStreamer Core `.text` −744 B；全镜像 32 位除法 helper 上限 409,816 B | 组件重链（E2）；要求全部产品 CPU 支持 `idivt` |
| ThinLTO | **不能缩小体积** | 排除 helper 迁移后，GStreamer `.text` **+30,548 B（+0.37%）**；此前的 −107,556 B 来自除法 helper 改为动态调用 | 本地 LLD 原型恢复原生绑定后对比（E2） |
| Machine Outliner | **不划算** | GStreamer ELF −2.07%，但主 RPM +2.24%，13 个运行时 RPM +125,692 B | 包级 A/B（E2） |
| Global Function Merging | **无效** | Dali3 真实对象中分配节 +10,760 B | 对象级（E1） |
| 符号可见性 | 需要换对象 | GStreamer Core 收益为 0；最大的符号表在 gRPC、libfst、USD、V8 | 普查（E1） |
| Kernel ThinLTO | 阻塞 | 该 ARM32 内核配置不支持 Clang LTO | 源码核实 |
| Kernel DCE | 待构建 | 构建指南已就绪，内网构建尚未进行 | — |

证据级别：E1 机制或源码证据；E2 组件受控 A/B；E3 RPi4 配对镜像静态比较。目前没有任何项达到 TV 产品验收。

### 三、全镜像普查发现的新方向

普查对象：Baseline 1247737 镜像 rootfs 中的 2,837 个 ELF，合计 636 MB。

| 方向 | 规模（静态上限或代理值） | 下一步 |
|---|---|---|
| 动态符号表瘦身 | `.dynsym` + `.dynstr` 共 64.1 MB；其中在镜像内没有直接使用者的导出约 48.6 MB。最大的是 gRPC（3.9 MB）和 libfst（3.0 MB） | 对 gRPC 做 version script 包级 A/B；需排除 dlsym、插件和 SDK 使用者 |
| 异常展开表缩减 | `.ARM.exidx` + `.ARM.extab` 共 22.9 MB | 统计纯 C 库所占比例，再做单包 A/B |
| 跨库重复代码 | TFLite 两个库约 4.6 MB，OpenBLAS 两个变体约 8.9 MB，gRPC 两个变体约 2.0 MB（按重名导出符号估算） | 由 owner 确认同源后改为共享一个库 |
| EHABI 精确 ICF | Dali3 因修复而少省的 47,544 B `.text`，大部分可以收回 | 本地 LLD 原型，用现有审计脚本验证 |
| 编译开关候选 | `-fno-semantic-interposition`；`--fix-cortex-a8` 检查；ARM 模式代码改 Thumb-2（OpenBLAS 约 8.9 MB 为 ARM 模式） | 逐项做单包 A/B |

附带发现（非 LLVM，可转交 owner）：镜像中包含 .NET `crossgen2`（9.7 MB），这是一个构建期 AOT 编译工具，是否需要装在设备上待确认。

### 四、下一步（按优先级）

1. 用包级 A/B 验证 gRPC 动态符号表瘦身。
2. 运行库 helper 共享调用：RPM A/B 已完成（E3）；下一步在 RPi4 上测除法 PLT 调用开销和 GStreamer 进程 PSS，并评估保持 `DT_NEEDED` 原有顺序的注入方式。
3. EHABI 精确 ICF 原型。
4. 与 TFLite、OpenBLAS、gRPC 的 owner 确认重复代码。
5. 纯 C 库的 unwind 表 A/B。
6. 在内网执行 Kernel DCE 构建。
7. 需要镜像级数字时，再用 sandbox 构建镜像。

## English

**Scope:** This is a **research phase** to identify every LLVM/LLD method that helps Tizen lightweighting; no formal review is submitted yet. TV Tizen is the target product, but the TV image is not yet LLD-adapted, so all validation uses **Tizen headed RPi4 (ARMv7l)**. All figures are **static bytes**, not PSS or performance; figures from different experiments are not additive; none is a TV product gain. `-Oz`, MLGO and Orderfile are covered by separate work and excluded here.

### 1. Summary

1. **Proven effective (3):**
   - Guarded RELR: −6.9 MB of relocation tables in the image;
   - EHABI-fixed Safe ICF: up to −4.2% component `.text`;
   - **newly found** shared runtime helpers: −1.67% GStreamer `.text`.
2. **Proven ineffective or not worthwhile (also results):**
   - ThinLTO does not reduce size: the earlier reduction was a side effect, and true `.text` is +0.37%;
   - Machine Outliner: smaller ELF but larger RPM;
   - Global Function Merging: objects grow.
3. **A real LLD correctness defect was found and fixed:** the original ARM ICF merged 77 functions with different exception-unwind descriptors in Dali3. The fix passes formal-branch regression with zero failures, and all 2,555 folds in real components audit as consistent.
4. **A full-image census found new directions:**
   - dynamic symbol tables are 10.1% of rootfs ELF bytes (64.1 MB);
   - unwind tables are 3.6% (22.9 MB);
   - TFLite, OpenBLAS and gRPC show clear cross-library duplicate code.

### 2. Method overview

| Method | Conclusion | Key figures (static) | Evidence |
|---|---|---|---|
| Guarded RELR | **Effective** | 1,329 ELF gained RELR in the experimental image; relocation sections −6,918,456 B, paired ELF −6,783,840 B; compressed download +117,941 B (Base drift) | Paired image (E3); formal-branch LLD regression 2,557 tests, 0 failures |
| Safe ICF + EHABI fix | **Effective after fix** | vs `--icf=none`: GStreamer ELF −17,264 B; Dali3 ELF −171,056 B (`.text` −4.2%). The fix keeps 98.1% (GStreamer) and 60.5% (Dali3) of the old saving | 169 exact-replay relinks (E2); 2,555/2,555 fixed folds consistent; old linker: 77 wrong folds |
| **Shared runtime helpers (new)** | **Effective** | GStreamer, 157 ELF: `.text` −137,584 B (−1.67%), loadable segments −121,828 B (−0.89%); no new library dependency, exports unchanged. GBS RPM A/B: 13 runtime RPMs −17,556 B (−0.31%), main RPM −2,084 B; QEMU audio-pipeline output byte-identical to Baseline. Image-wide static ceiling 735,400 B in 594 ELF | 157/157 exact-replay relinks (E2) + single-variable GBS package build (E3, 1304/1304 compile argv identical); `DT_NEEDED` order change needs review; ARM performance and PSS not tested |
| ARM hardware divide | Small; CPU scope needed | GStreamer Core `.text` −744 B; image-wide 32-bit divide-helper ceiling 409,816 B | Component relink (E2); requires `idivt` on every product CPU |
| ThinLTO | **No size reduction** | With helper migration removed, GStreamer `.text` **+30,548 B (+0.37%)**; the earlier −107,556 B came from division helpers moving to dynamic calls | Local LLD prototype restoring native binding (E2) |
| Machine Outliner | **Not worthwhile** | GStreamer ELF −2.07% but main RPM +2.24%; 13 runtime RPMs +125,692 B | Package A/B (E2) |
| Global Function Merging | **Ineffective** | Real Dali3 object: allocated sections +10,760 B | Object level (E1) |
| Symbol visibility | Needs retargeting | 0 gain on GStreamer Core; the largest symbol tables are in gRPC, libfst, USD, V8 | Census (E1) |
| Kernel ThinLTO | Blocked | This ARM32 kernel configuration does not support Clang LTO | Source check |
| Kernel DCE | Pending build | Build guide ready; internal build not yet run | — |

Evidence levels: E1 mechanism or source evidence; E2 controlled component A/B; E3 paired RPi4 image static comparison. No item has reached TV product acceptance.

### 3. New directions from the full-image census

Census scope: 2,837 ELF in the Baseline 1247737 rootfs, 636 MB in total.

| Direction | Scale (static ceiling or proxy) | Next step |
|---|---|---|
| Dynamic symbol table trimming | `.dynsym` + `.dynstr` = 64.1 MB; about 48.6 MB belongs to exports with no direct importer in the image. Largest: gRPC (3.9 MB), libfst (3.0 MB) | gRPC version-script package A/B, after ruling out dlsym, plugin and SDK consumers |
| Unwind table reduction | `.ARM.exidx` + `.ARM.extab` = 22.9 MB | Measure the pure-C share, then a single-package A/B |
| Cross-library duplicate code | TFLite pair ~4.6 MB, OpenBLAS variants ~8.9 MB, gRPC variants ~2.0 MB (estimated from same-name exports) | Owners confirm a common source, then share one library |
| EHABI-precise ICF | Recover most of the 47,544 B of Dali3 `.text` lost to the fix | Local LLD prototype, checked with the existing auditor |
| Compiler/linker switch candidates | `-fno-semantic-interposition`; `--fix-cortex-a8` check; Thumb-2 for ARM-mode code (OpenBLAS ~8.9 MB is ARM mode) | Single-package A/B for each |

Side finding outside LLVM, for the owner: the image ships .NET `crossgen2` (9.7 MB), a build-time AOT compiler; whether it is needed on the device is unconfirmed.

### 4. Next steps (by priority)

1. Package A/B of gRPC dynamic symbol trimming.
2. Shared runtime helpers: RPM A/B done (E3); next, measure division PLT-call cost and GStreamer process PSS on RPi4, and evaluate an injection point that keeps the original `DT_NEEDED` order.
3. EHABI-precise ICF prototype.
4. Confirm the TFLite, OpenBLAS and gRPC duplicates with their owners.
5. Unwind-table A/B for pure-C libraries.
6. Kernel DCE build on the internal machine.
7. Sandbox image build only where an image-level figure is required.
