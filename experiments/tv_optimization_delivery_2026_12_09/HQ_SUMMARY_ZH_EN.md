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
3. **找到并修复了 LLD 的一个真实正确性问题：** 原版 LLD 的 ICF 在 Dali3 中把 77 处异常展开信息不同的函数合并成了一份。修复版在正式分支上回归测试 0 失败，实际组件中的 2,555 处折叠全部审计一致。在此基础上，我们自研了 **EHABI 感知 ICF v2**：异常展开信息完全相同的函数仍可合并。v2 把 Dali3 的收益保留率从 60.5% 提高到 **99.0%**，3,167 处折叠全部通过输入级审计。v2 通过完整 LLD 回归（2,560 项，0 失败）和 5 类新增负例测试。我们还写了一个最小 C++ 程序，在 QEMU ARM 中复现了这个缺陷造成的**运行时错误**：上游 LLD 22.1.8 把只有 catch 类型不同的两个函数合并后，`catch (long)` 接住了 `int` 异常；修复版和 v2 结果正确（本地原型，E4）。**LLVM 最新主线（2026-12-10）上同样能复现**；两套补丁已移植到主线，`check-lld` 2,648 项 0 失败。公开检索未见上游有该问题的已知报告，上游复现材料已准备好。
4. **通过全镜像数据普查找到新方向：**
   - 动态符号表占镜像 ELF 的 10.1%（64.1 MB）；
   - 异常展开表占 3.6%（22.9 MB）；
   - TFLite 的两个库中，经逐字节比较确认有 438 KB 完全相同的函数体。

### 二、方法全景

| 方法 | 结论 | 关键数字（静态） | 证据 |
|---|---|---|---|
| Guarded RELR | **有效** | 实验镜像中 1,329 个 ELF 启用；重定位节 −6,918,456 B，配对 ELF −6,783,840 B；压缩下载包 +117,941 B（Base 输入有漂移） | 镜像配对（E3）；正式分支 LLD 回归 2,557 项，0 失败 |
| Safe ICF + EHABI 修复 | **有效（修复后）** | 相对 `--icf=none`：GStreamer ELF −17,264 B；Dali3 ELF −171,056 B（`.text` −4.2%）。修复后保留了原收益的 98.1%（GStreamer）和 60.5%（Dali3）；**v2 原型**把 Dali3 提高到 98.95%（`.text` −119,104 B，原版 −120,364 B） | 169 个链接产物精确复现后重链（E2）；修复后 2,555/2,555、v2 3,167/3,167 折叠审计一致；原版 77 处错误折叠。v2：`check-lld` 2,560 项 0 失败；5 类负例不折叠；QEMU 中原版 catch 结果错误，修复版和 v2 正确 |
| **运行库 helper 共享调用（新）** | **有效** | GStreamer 157 个 ELF：`.text` −137,584 B（−1.67%），加载段 −121,828 B（−0.89%）；不新增库依赖，导出符号不变。GBS RPM A/B：13 个运行时 RPM −17,556 B（−0.31%），主 RPM −2,084 B；QEMU 音频管线输出与 Baseline 逐字节一致。全镜像静态上限 735,400 B（594 个 ELF） | 157/157 精确复现后重链（E2）+ 单变量 GBS 包构建（E3，1304/1304 编译参数一致）；改为在链接行末尾注入后，GBS 包构建中 157/157 个 ELF 的 `DT_NEEDED` 集合和顺序都与 Baseline 一致，体积收益不变（E4）。**RPi4 真机：** 每次除法的耗时与静态 helper 相比只差 0.4–0.7%；GStreamer 计算型管线的耗时无法区分，短 WAV 管线慢约 1.2%（CPU 频率在 0.6–1.5 GHz 间波动，证据偏弱）；单个进程 PSS −13 KiB，但 GStreamer 库的 Private Dirty +12 KiB，因为每个进程都要写新增的 GOT 项（E5）。产品化形态的 **Clang 驱动选项原型**（`-fshared-libgcc-helpers`，默认关闭）：5 个目标的重链结果与上述方案逐字节一致，Clang 驱动测试无新增失败；ARM 性能和 PSS 未测 |
| ARM 硬件除法 | **体积小，性能收益大**；需确认 CPU 范围 | GStreamer Core `.text` −744 B；全镜像 32 位除法 helper 上限 409,816 B。**RPi4 真机：32 位除法耗时只有软件 helper 的约 10%**（约 6.3 ns 对 59–61 ns）；64 位除法仍走 helper，没有变化 | 组件重链（E2）+ 真机微基准（E5）；要求全部产品 CPU 支持 `idivt`（RPi4 支持） |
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
| 动态符号表瘦身 | `.dynsym` + `.dynstr` 共 64.1 MB；其中在镜像内没有直接使用者的导出约 48.6 MB。最大的是 gRPC（3.9 MB）和 libfst（3.0 MB）。细分：3 个 gRPC 库外泄了约 5,900 个内嵌 absl 符号（约 1.4 MB）；全镜像前 30 个库中弱绑定的 C++ 导出约 20.7 MB，是 `-fvisibility-inlines-hidden` 的筛选上限（与前者重叠，不能相加） | 对 gRPC 做 version script 包级 A/B；需排除 dlsym、插件和 SDK 使用者 |
| 异常展开表缩减 | `.ARM.exidx` + `.ARM.extab` 共 22.9 MB。Tizen ARM 默认编译参数对 C 代码也加 `-fexceptions`。没有 C++ 异常特征的 1,880 个 ELF 共 3.09 MB（其中 extab 只有 0.54 MB；exidx 要去掉需要连 unwind 表一起关，会影响崩溃栈回溯） | **已做 GStreamer 包级 A/B（E3/E4）：** C 代码加 `-fno-exceptions` 后，157 个 ELF 减少 206,180 B（−1.49%），13 个运行时 RPM 减少 90,648 B（−1.59%）；但 C 函数原有的 unwind 条目从 19,392 个降到 156 个，QEMU 中的栈回溯从 7 帧变成 1 帧。**结论：** 这部分体积就是栈回溯能力本身，只有在产品明确不需要设备端回溯时才可以考虑，需要产品 owner 决定 |
| 跨库重复代码 | TFLite 两个库：函数体逐字节相同 438,088 B；另有最多 2.02 MB 只是地址不同，调用目标都相同；还有 2,524 个函数未能判定。之前按同名符号估算的 4.6 MB 偏高。gRPC 两个变体逐字节相同的只有 20,720 B，**不再作为方向**。OpenBLAS 两个变体约 8.9 MB，仍只是按同名符号估算 | TFLite 请 owner 确认两者内嵌的 TFLite 版本是否相同，再评估是否共享一个库 |
| EHABI 精确 ICF | **已完成本地原型**：Dali3 因修复少省的 47,544 B `.text` 收回了 46,284 B | 已通过 `check-lld` 和 QEMU 异常测试；下一步做组件包构建 |
| 编译开关候选 | `-Bsymbolic-functions`：GStreamer 的 Meson 本来就开启了，重链后只有 CUDA 库变化（−5,592 B），全镜像只有符号重定位、可以靠它消除的脏页仅 150 页，**收益小，暂停**。ARM 模式代码：导出函数中 ARM 模式约 41.4 MB（估算值），但无法区分是手写汇编还是编译生成；已有构建记录中未见 `-marm` 和 `--fix-cortex-a8`。非 ALLOC 残留节 5.4 MB，主要在 tizen-debug 包中 | Thumb-2 需要先找到 OpenBLAS 的构建参数和源码；其余暂不跟进 |

### 运行时内存（下一阶段）

已有 RPi4 Idle 快照（51 个常驻进程，PSS 共 270 MB）的离线拆分：ELF 文件映射占 48.5%（其中 Private Dirty 44 MB，占 16.4%），匿名内存（heap、栈、JIT）占 44.1%，设备和 GPU 占 6.9%。最大的单一 Private Dirty 来源是 Chromium 的 `libchromium-impl.so`（5.8 MB，其中 5.0 MB 落在重定位写入的 RELRO 区域）。RELR 的真机 A/B 受重启和显示状态干扰，暂不作为结论。

重定位脏页普查（静态，E1）：`libchromium-impl.so` 加载时必然被重定位写到的页有 1,452 页（5,808 KiB），与 G0 实测的 Private Dirty（5,808 KiB）完全相同。由此可以判断，Chromium 的脏页基本都来自重定位，其中 947 页只含相对重定位。但 Chromium 用的是它自带的 LLD，这部分需要由 Chromium owner 在 Chromium 的构建中处理（例如采用相对布局的 vtable），不能算作 Tizen LLD 的收益。全镜像只由符号重定位造成的脏页仅 150 页，说明 `-Bsymbolic` 一类的绑定选项对运行时内存帮助很小。

**同一镜像的真机验证（RT2c，E5）：** 在 RPi4 上取 Private Dirty 最大的 30 个库，并从设备上直接复制这些库计算。实测 Private Dirty 合计 17.5 MB，"重定位必然写到的页数 × 加载该库的进程数"合计 18.6 MB，逐库量级基本吻合。其中 27 个是小型基础库（libc、libglib、libz、libsystemd 等），每个只有 2–6 个页被重定位写到，但被 20–50 个进程分别加载，合计实测 13.9 MB。这说明 ELF 的私有脏页主要是"每个进程各自做一次重定位"的固定开销。一页里只要还有一个重定位就会被写脏，所以单纯减少重定位数量作用有限：只含符号重定位的页仅 41 页次，只含相对重定位的页也只占约一半。更有效的方向是减少每个库的可写页数，或让多个进程共享重定位后的页（例如类似 Android 的 RELRO 共享，或从预先初始化好的进程 fork），这需要加载器和启动方式配合，是下一阶段的研究课题。

附带发现（非 LLVM，可转交 owner）：镜像中包含 .NET `crossgen2`（9.7 MB），这是一个构建期 AOT 编译工具，是否需要装在设备上待确认。

### 四、下一步（按优先级）

1. 用包级 A/B 验证 gRPC 动态符号表瘦身。
2. 运行库 helper 共享调用：包级 A/B 已完成，依赖顺序问题也已在包构建中解决（研究用的 shim 方式）；产品化形态建议在 Clang 驱动中加一个选项（原型已完成）。RPi4 真机测试没有发现明显的性能代价；代价是每个进程多写几页 GOT。
3. EHABI 感知 ICF v2：LLD 回归和 QEMU 异常测试已通过；下一步做组件级包构建和真机异常路径测试。是否向上游报告该缺陷，研究阶段结束后再定。
4. 请 TFLite owner 确认两个库内嵌的 TFLite 版本是否相同；请 Chromium owner 评估减少重定位脏页的构建选项。
5. unwind 表：GStreamer A/B 已完成，体积与栈回溯二选一，需要产品 owner 决定设备端回溯是否必需。
6. 在内网执行 Kernel DCE 构建。
7. 运行时内存：评估"减少每个库的可写页数"和"跨进程共享重定位后的页"两类方案的可行性；确认产品 CPU 是否都支持硬件除法。
8. 需要镜像级数字时，再用 sandbox 构建镜像。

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
3. **A real LLD correctness defect was found and fixed:** the original ARM ICF merged 77 functions with different exception-unwind descriptors in Dali3. The fix passes formal-branch regression with zero failures, and all 2,555 folds in real components audit as consistent. Building on it, we developed **EHABI-aware ICF v2**: functions with identical unwind information may still fold. v2 raises Dali3 saving retention from 60.5% to **99.0%**, with all 3,167 folds passing the input-level audit. v2 passes the full LLD regression (2,560 tests, 0 failures) and 5 new classes of negative tests. A minimal C++ program reproduces the defect's **runtime failure** under QEMU ARM: upstream LLD 22.1.8 folds two functions that differ only in catch type, so `catch (long)` catches an `int` exception; the repaired linker and v2 behave correctly (local prototype, E4). **It also reproduces on current LLVM main (2026-12-10)**; both patches port to main with `check-lld` 2,648 passed, 0 failed. A public search found no known upstream report, and an upstream reproducer package is prepared.
4. **A full-image census found new directions:**
   - dynamic symbol tables are 10.1% of rootfs ELF bytes (64.1 MB);
   - unwind tables are 3.6% (22.9 MB);
   - the two TFLite libraries share 438 KB of byte-identical function bodies, confirmed by byte comparison.

### 2. Method overview

| Method | Conclusion | Key figures (static) | Evidence |
|---|---|---|---|
| Guarded RELR | **Effective** | 1,329 ELF gained RELR in the experimental image; relocation sections −6,918,456 B, paired ELF −6,783,840 B; compressed download +117,941 B (Base drift) | Paired image (E3); formal-branch LLD regression 2,557 tests, 0 failures |
| Safe ICF + EHABI fix | **Effective after fix** | vs `--icf=none`: GStreamer ELF −17,264 B; Dali3 ELF −171,056 B (`.text` −4.2%). The fix keeps 98.1% (GStreamer) and 60.5% (Dali3) of the old saving; the **v2 prototype** raises Dali3 to 98.95% (`.text` −119,104 B vs −120,364 B original) | 169 exact-replay relinks (E2); 2,555/2,555 fixed and 3,167/3,167 v2 folds consistent; old linker: 77 wrong folds. v2: `check-lld` 2,560 tests, 0 failures; 5 negative-test classes not folded; under QEMU the original linker gives a wrong catch result while the repaired linker and v2 are correct |
| **Shared runtime helpers (new)** | **Effective** | GStreamer, 157 ELF: `.text` −137,584 B (−1.67%), loadable segments −121,828 B (−0.89%); no new library dependency, exports unchanged. GBS RPM A/B: 13 runtime RPMs −17,556 B (−0.31%), main RPM −2,084 B; QEMU audio-pipeline output byte-identical to Baseline. Image-wide static ceiling 735,400 B in 594 ELF | 157/157 exact-replay relinks (E2) + single-variable GBS package build (E3, 1304/1304 compile argv identical); with injection at the end of the link line, the GBS package build keeps the `DT_NEEDED` set and order equal to Baseline in 157/157 ELF, with the same size saving (E4). **On RPi4:** per-divide time is within 0.4–0.7% of the static helper; GStreamer's compute pipeline time is indistinguishable, and a short WAV pipeline is ~1.2% slower (CPU frequency varied 0.6–1.5 GHz, weak evidence); process PSS −13 KiB, but GStreamer library Private Dirty +12 KiB because each process writes the extra GOT entries (E5). A **Clang driver option prototype** for the product form (`-fshared-libgcc-helpers`, off by default): relinks of 5 targets are byte-identical to the above, with no new Clang driver test failures; ARM performance and PSS not tested |
| ARM hardware divide | **Small size gain, large speed gain**; CPU scope needed | GStreamer Core `.text` −744 B; image-wide 32-bit divide-helper ceiling 409,816 B. **On RPi4, a 32-bit divide takes ~10% of the software helper's time** (~6.3 ns vs 59–61 ns); 64-bit divide still uses a helper and is unchanged | Component relink (E2) + device microbenchmark (E5); requires `idivt` on every product CPU (RPi4 has it) |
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
| Dynamic symbol table trimming | `.dynsym` + `.dynstr` = 64.1 MB; about 48.6 MB belongs to exports with no direct importer in the image. Largest: gRPC (3.9 MB), libfst (3.0 MB). Breakdown: three gRPC libraries leak ~5,900 embedded absl symbols (~1.4 MB); weakly bound C++ exports in the top 30 libraries total ~20.7 MB, a screening ceiling for `-fvisibility-inlines-hidden` (overlaps the former; not additive) | gRPC version-script package A/B, after ruling out dlsym, plugin and SDK consumers |
| Unwind table reduction | `.ARM.exidx` + `.ARM.extab` = 22.9 MB. Tizen's ARM default flags add `-fexceptions` to C code too. 1,880 ELF without C++ exception markers hold 3.09 MB (only 0.54 MB of it extab; removing exidx would mean dropping unwind tables entirely, which breaks crash backtraces) | **GStreamer package A/B done (E3/E4):** `-fno-exceptions` for C code cuts 157 ELF by 206,180 B (−1.49%) and 13 runtime RPMs by 90,648 B (−1.59%); but C functions' unwind entries drop from 19,392 to 156, and a QEMU backtrace shrinks from 7 frames to 1. **Conclusion:** these bytes are the backtrace capability itself; viable only if the product explicitly does not need on-device backtraces, which is a product-owner decision |
| Cross-library duplicate code | TFLite pair: 438,088 B of byte-identical function bodies; up to 2.02 MB more differ only in addresses with the same call targets; 2,524 functions unresolved. The earlier 4.6 MB same-name estimate was high. gRPC variants: only 20,720 B byte-identical, **dropped as a direction**. OpenBLAS variants ~8.9 MB, still only a same-name estimate | Ask the TFLite owners whether both embed the same TFLite revision, then evaluate sharing one library |
| EHABI-precise ICF | **Local prototype done**: recovers 46,284 B of the 47,544 B Dali3 `.text` lost to the fix | `check-lld` and QEMU exception tests passed; next, a component package build |
| Compiler/linker switch candidates | `-Bsymbolic-functions`: GStreamer's Meson already enables it; a relink changes only the CUDA library (−5,592 B), and image-wide only 150 dirty pages come solely from symbol relocations, so the **gain is small; paused**. ARM-mode code: ~41.4 MB of exported functions are ARM mode (estimate), but handwritten assembly and compiler output cannot be separated; no `-marm` or `--fix-cortex-a8` in available build records. Non-ALLOC residual sections: 5.4 MB, mostly in the tizen-debug package | Thumb-2 first needs OpenBLAS build flags and source; others not pursued for now |

### Runtime memory (next phase)

Offline split of the saved RPi4 idle snapshot (51 resident processes, 270 MB PSS): ELF file mappings 48.5% (Private Dirty 44 MB, 16.4%), anonymous memory (heap, stack, JIT) 44.1%, device and GPU 6.9%. The largest single Private Dirty source is Chromium's `libchromium-impl.so` (5.8 MB, 5.0 MB of it in relocation-written RELRO). The on-device RELR A/B was confounded by reboot and display state and is not used as a result.

Relocation dirty-page census (static, E1): `libchromium-impl.so` has 1,452 pages (5,808 KiB) that relocation processing must write at load, exactly equal to its measured G0 Private Dirty (5,808 KiB). Chromium's dirty pages therefore come essentially from relocations, 947 pages of them relative-only. Chromium is linked by its own bundled LLD, so this belongs to the Chromium owners (for example, relative-layout vtables in the Chromium build) and is not a Tizen LLD gain. Image-wide, only 150 dirty pages come solely from symbol relocations, so `-Bsymbolic`-type binding options help runtime memory little.

**Same-image device check (RT2c, E5):** on RPi4 we took the 30 libraries with the most Private Dirty and analysed the copies pulled from the device. Measured Private Dirty totals 17.5 MB; "pages written by relocation × processes loading the library" totals 18.6 MB, matching library by library in magnitude. 27 of them are small base libraries (libc, libglib, libz, libsystemd, etc.) with only 2–6 relocation-written pages each, but loaded separately by 20–50 processes, 13.9 MB measured in total. ELF private dirty memory is therefore mainly the fixed cost of every process doing its own relocation. A page is dirtied as long as one relocation remains on it, so merely reducing relocation counts helps little: pages with only symbol relocations account for 41 page-process incidences, and pages with only relative relocations for about half. More effective directions are fewer writable pages per library, or sharing relocated pages across processes (for example Android-style RELRO sharing, or forking from a pre-initialised process); these need loader and launch-model support and are a next-phase research topic.

Side finding outside LLVM, for the owner: the image ships .NET `crossgen2` (9.7 MB), a build-time AOT compiler; whether it is needed on the device is unconfirmed.

### 4. Next steps (by priority)

1. Package A/B of gRPC dynamic symbol trimming.
2. Shared runtime helpers: package A/B done, and the dependency-order issue is solved in a package build (research shim); the suggested product form is a Clang driver option (prototype done). RPi4 device tests found no clear performance cost; the cost is a few extra GOT pages written per process.
3. EHABI-aware ICF v2: LLD regression and QEMU exception tests passed; next, a component package build and on-device exception-path tests. Whether to report the defect upstream is decided after the research phase.
4. Ask the TFLite owners whether both libraries embed the same TFLite revision; ask the Chromium owners to evaluate build options that reduce relocation dirty pages.
5. Unwind tables: GStreamer A/B done; size and backtraces are a trade-off, pending a product-owner decision on whether on-device backtraces are required.
6. Kernel DCE build on the internal machine.
7. Runtime memory: assess the feasibility of fewer writable pages per library and of sharing relocated pages across processes; confirm hardware-divide support on every product CPU.
8. Sandbox image build only where an image-level figure is required.
