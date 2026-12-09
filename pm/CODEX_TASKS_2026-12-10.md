# Codex 任务批次 2026-12-10（PM：Claude Code）

**基线：** 研究仓库 main `01d47e5`（交接时为 `ffcc8f1`，之后增量 `491a6a6`、`5df5a9a`、`01d47e5` 已由 PM 核实）
**目标：** 2026-12-11 周五总部汇报前，交付两类成果：
- 正式分支上的实际回归；
- 修复后 Safe ICF 的代表组件实测，以及 ThinLTO 适配问题的定量结论。

**执行顺序：** T4 → T3（与 T1 构建并行）→ T1 → T2。每项完成后立即提交到研究仓库 main，不建 PR，不等全批完成。

## 共同约束（每项都适用）

- **不做：** `-Oz`、MLGO、Orderfile。不连接设备，不刷机，不启动 QuickBuild，不提交 Gerrit 或上游。不改动任何已保存补丁的内容，不重复已完成的 RELR/ICF 普通单包实验或 ThinLTO A/B。
- **只用现有输入：** 使用已有的源码、依赖根、对象、bitcode、最终链接 argv，不重建 RPM。
- **单变量对照：** 每个对照只允许改变一个变量。在采信 Candidate 之前，Baseline replay 必须与原产物 SHA-256 完全一致。
- **资源：**
  - LLVM 构建目录放在本机 NVMe scratch，不放在 `/home` HDD 上；
  - 每次重任务前确认可用内存 ≥ 10 GiB；
  - 构建 `-j4`，`check-lld` 用 `-j2`，同一时间只跑一个重任务；
  - 资源不满足时记录为 BLOCKED，不强行执行。
- **公开范围：** 大型产物（构建目录、ELF、RPM、完整日志）只保留在本地 workspace。公开仓库只提交脱敏报告、脚本、精选证据和哈希，不写入私有主机路径或凭据。
- **状态用语：** 没有实测就写 NOT_TESTED，外部原因写 BLOCKED，测试失败写 FAIL。QEMU 结果只代表功能，不代表 ARM 性能。静态字节不等于 PSS。

---

## T4（P0，轻量）ThinLTO 默认关闭配置的评审基线刷新

1. 只读获取 `scm/meta/qb` master 当前 HEAD，与评审包记录的 `17ee556f21f4eaa86b5c4917e95b7dd03d4e1d47` 比较。
2. HEAD 未变：只记录"评审基线未变"。HEAD 已变：
   - 对新 master 执行 `git apply --check comprehensive_delivery_batch_01/task_c_thinlto/base-default-off.patch`；
   - 用现有 `experiments/thinlto_platform_adaptation/validate_macros.py` 的 16 组矩阵重跑宏展开（不要重写工具）；
   - 列出 Base/Unified `project_config` 中与 ThinLTO 宏相关的差异。
3. 产出：在 `experiments/comprehensive_delivery_batch_01/task_c_thinlto/` 下追加 `REVIEW_BASE_REFRESH_2026-12-10.md`。
4. 停止条件：补丁无法应用。此时只报告冲突位置，不修改补丁。

## T3（P0，轻量）ThinLTO 运行库 helper 绑定的平台定量与一次重链确认

**背景（PM 已只读核实）：** 已有分类器只看 `DT_NEEDED`，因此得出"173 个配对 ELF 中只有 HarfBuzz-subset 受影响"。但 GStreamer 的 157 个 ELF 两侧本来都依赖 `libgcc_s`，导入层面的实际情况是：
- GStreamer：**111/157 个 ELF 新增 354 个 `__aeabi_*@GCC_3.5` 动态导入**，没有一处减少；
- Dali3 ThinLTO：10 个 ELF 中有 5 个出现同类新增；
- GStreamer ThinLTO 的 `.text` 合计 −110,612 B，全部来自这 111 个 ELF；其余 46 个 ELF 合计 +1,252 B；
- `libgcc.a` 中 `__udivsi3` 为 604 B、`__divsi3` 为 660 B、`__udivmoddi4` 为 254 B。

PM 的判断是：GStreamer 的 `.text` 下降主要是 helper 静态副本迁移到了 `libgcc_s`。**这一点待本任务证实。**

1. **审计器 v2：** 在 `task_d_libgcc/audit_qb_thinlto.patch` 的基础上，增加"按导入统计的运行库 helper 变化"：
   - 识别对象：`.dynsym` 中带 `GCC_*` 版本、或属于 libgcc helper 名单的 UND 符号的新增或删除；
   - 判定与 `DT_NEEDED` 是否变化无关；
   - 输出分类 `RUNTIME_HELPER_IMPORT_CHANGED`，归入 `CHANGED_REVIEW_REQUIRED`；
   - 用 GStreamer 和 Dali3 的已保存 `elf-raw.json` 做正例与反例自测。
2. **全量定量：** 对所有已保存的 ThinLTO 配对产物运行 v2，按包列出受影响 ELF 数、新增导入数、按符号分布。产物包括：GStreamer、Dali3、HarfBuzz/FFmpeg、RE2、libpng/json-c/libwebp、nsjail、libphonenumber 中原始数据仍在的部分。**不重建。**
3. **归因（直接证据）：**
   - 从 GStreamer Baseline 构建根中实际的 `libgcc.a`，读取各 helper 成员的 `.text` 字节序列；
   - 在受影响 ELF 的 Baseline 与 Candidate 可执行段中做精确字节匹配，确认 Baseline 含静态副本、Candidate 不含；
   - 计算 GStreamer `.text` −109,360 B 中可直接归因于 helper 迁移的字节数和比例。
4. **一次重链确认：**
   - 在 GStreamer Candidate 根中选 2 个受影响 DSO，建议 `libgstaudiobuffersplit.so` 和 `libges-1.0.so`；
   - R0：原 Candidate `ld.lld` argv 原样重放，必须与原产物 SHA 一致；
   - R1：只追加 `-Wl,--undefined=<该 DSO 新增的 helper 名>` 和 `--why-extract`；
   - 验证 R1 中这些导入消失、helper 从 `libgcc.a` 静态提取，并记录 `.text` 差值。
5. **报告：**
   - 写入 `experiments/thinlto_runtime_helper_binding_2026_12_10/REPORT.md`；
   - 结论区分"字节迁移"与"跨模块优化"；
   - 写明对 64 位除法热路径的 PLT 调用影响（性能 NOT_TESTED）；
   - 给出两个处置选项：A. 接受共享绑定，在 ABI 账本中登记；B. 后续评估 LLD 侧"运行库 libcall 优先静态归档定义"的原型。**本任务不改 LLVM。**
6. **停止条件：** R0 无法复现原 SHA。此时停止该 DSO 的重链，只交付第 1–3 步。

## T1（P0，构建）EHABI 正确性补丁的正式分支回归，以及 RELR + EHABI 合并树回归

**输入：**
- `comprehensive_delivery_batch_01/task_a_relr/formal-relr.patch`，SHA-256 `b683e10c…82ef`；
- `comprehensive_delivery_batch_01/task_b_ehabi/ehabi-correctness.patch`，SHA-256 `9cbf16c3…170b`；
- `task_a_relr` 已有的 LLVM git 仓库，用 `git worktree add` 新建工作树，不修改原工作树和原证据目录。

1. `git fetch` 正式 `tizen_base`，记录 HEAD。
   - 若 HEAD 仍是 `d690b3a182db27ea100b574c5b31c352ffc90aef`：RELR 已有的 2,557/0 结论继续有效。
   - 若 HEAD 已变：记录 `lld/` 下的变更文件，并额外构建一棵 **RELR-only** 树重跑回归。旧计数不能挂到新 HEAD 上。
2. 新建两棵工作树：
   - **E 树：** HEAD + EHABI 补丁；
   - **C 树：** HEAD + RELR 补丁 + EHABI 补丁，按此顺序应用。
   
   每次先 `apply --check`，再核对补丁 SHA-256，最后 `diff --check`。**出现冲突即停止**，报告冲突，不手工修改补丁语义。
3. 构建配置与 `task_a_relr` 相同：Release、开启断言、`LLVM_ENABLE_PROJECTS=lld`、目标 `ARM;AArch64;X86`、宿主 gcc/g++。命令：
   ```sh
   ninja -j4 lld llvm-mc llvm-readelf FileCheck
   ninja -j2 check-lld
   ```
   定向 lit：E 树跑 EHABI 的 6 项（名单取自 `task_b_ehabi/focused-lit.log`）；C 树跑这 6 项加 `tizen-arm-default-relr.s`。
4. 出现任何 FAIL 时，用同一配置构建未加补丁的 HEAD，并在同一失败用例上对照，给出归因。**不能把 Parent 上的计数当作正式分支结果。**
5. 记录：每棵树的 `ld.lld` SHA-256 和版本字符串、通过/不支持/失败计数、wall 时间和最大 RSS。**保留 E 树的 `ld.lld`，供 T2 使用。**
6. 产出：
   - 报告写入 `experiments/formal_regression_2026_12_10/REPORT.md`；
   - 只有全部通过时，才把 `DELIVERY_MATRIX.md` 中 EHABI 一行改为"已在正式分支实测"，并注明 HEAD 和计数；
   - 不加入 Safe ICF 默认策略，不推送 Gerrit。

## T2（P0/P1，只重链）修复后 Safe ICF 的代表组件实测

**依据：** 固定约束中写明的例外——"ICF 正确性修复后的必要验证"。本任务不重复修复前的普通单包实验。

**链接器：** T1 E 树的 `ld.lld`（正式分支加 EHABI 修复，不含 RELR Guard）。

**对象：**
- GStreamer 1.24.11 Baseline（409 依赖根，原生对象）：所有保存了最终 `ld.lld` argv 的链接目标，至少包括 `libgstreamer-1.0`、`libgstbase-1.0`、`libges-1.0`；
- Dali3 3.0.0 Baseline 的 10 个 ELF。

**每个 DSO 的三个对照臂：**

| 臂 | 内容 | 要求 |
|---|---|---|
| R0 | 原 LLD、原 argv 重放 | 必须与原产物 SHA 一致；不一致则排除该 DSO 并记录原因 |
| R1 | 新 LLD、原 argv，显式加 `--icf=none` | — |
| R2 | 新 LLD、原 argv，加 `--icf=safe --print-icf-sections` | **R1→R2 唯一变量是 `--icf`** |

同时记录 R0 与 R1 的差异，用来说明换用链接器本身的影响。

**R2 相对 R1 的比较项：**
- ELF 字节、`.text`、`.ARM.exidx`、`.ARM.extab`、PT_LOAD filesz 与 memsz、`.dynsym`、`.rel.dyn`、被折叠的节数；
- 静态 ABI：SONAME、DT_NEEDED、导出、导入和版本需求；
- 安全属性：RELRO、GNU_STACK、W+X、TEXTREL；
- `llvm-readelf --unwind` 能否全部解析；
- **EHABI 语义审计：** 用现有 `icf_ehabi_audit.py` 和 `icf_ehabi_survivor.py`（位于 `LLD_Image_Check/results/2026-12-03-safe-icf-ehabi-fold-audit/`）审计 R2，预期**语义混合折叠组为 0**。

**可选功能检查：** 若时间允许，用 GStreamer R2 的 Core 和 base 库，以现有私有载荷方式跑既有 QEMU WAV 管线和 `gst-inspect`。这只证明功能，不代表性能。

**可选第二变量 R3：** 必须在 R1、R2 都完成后才做。R3 = 新 LLD、`--icf=none -O2`，与 R1 比较字符串尾合并的增量。决策规则：两个组件的 ELF 降幅都低于 0.05% 时，把 LLD `-O2` 在账本中关闭为"无实际增量"。

**不打 RPM。** RPM、PSS 和性能都写 NOT_TESTED。

**产出：** `experiments/safe_icf_postfix_components_2026_12_10/REPORT.md`，内容要区分"修复后组件收益"和"修复前镜像收益"，二者不能相加。

**停止条件：** EHABI 审计出现任何语义混合组时，立即停止并报告。这说明修复不完整，后续数字不得用于汇报。

---

## 交给用户或 owner 的项（不是 Codex 任务）

- **K1（P0）：** 在内网机器按 `build_guides/rpi4_kernel_dce_61280/README.md` 执行 `baseline`，再执行 `dce`，然后带回 analyzer 摘要。这是周五最缺的量化项；周五前没有结果就如实写 NOT_TESTED。
- **正式评审提交：** 由 owner 按 `experiments/formal_review_submission_2026_12_09/OWNER_STEPS.md` 执行。RELR 现在就可以提交；EHABI 等 T1 通过后再提交；ThinLTO 只提交 `base-default-off.patch`。

---

# 夜间追加任务（2026-12-10 夜间无人值守，T1–T4 完成后依次执行）

## 无人值守规则

- **进度文件：** 维护 `experiments/overnight_2026_12_10/STATUS.json`。每项任务开始和结束时都更新，记录状态（`RUNNING` / `PASS` / `PARTIAL` / `FAIL` / `BLOCKED` / `SKIPPED`）、开始和结束时间、对应提交 SHA、一句话结论。
- **出错处理：** 任一任务遇到停止条件、BLOCKED 或环境错误时，记录证据和原因，**跳到下一项可以独立执行的任务**，不要原地反复重试。同一命令最多重试 1 次，且只能在先排除了可修复的本地原因之后。
- **提交：** 每项完成后立即提交研究 main 并推送。推送失败时先在本地提交，记录失败原因，继续后面的任务。
- **硬性禁止：** 不连接设备，不启动 QB，不推送 Gerrit，不提交上游，不改动已保存的补丁，不安装系统包，不改系统配置，不删除已有实验目录或证据，不做 `-Oz`、MLGO、Orderfile。
- **资源：**
  - 同一时间只允许一个重任务（LLVM 构建或 `check-lld`）；
  - 重链接一律串行，单进程执行；
  - 可用内存低于 8 GiB 时暂停新的重任务，每 10 分钟复查一次，最多等待 2 小时，超时则把该项记为 BLOCKED，然后继续后面的轻量任务；
  - 构建目录放在 NVMe scratch。

## T5（P1，条件执行）LLD 原型：LTO 后端生成的运行库调用优先绑定静态归档定义

**前置条件（必须同时满足，否则记为 SKIPPED 并写明原因）：**
1. T3 的 R1 已证实：加 `--undefined` 后，helper 恢复为从 `libgcc.a` 静态提取；
2. T1 的 E 树已成功构建。

1. **工作树：** 从 T1 的 E 树（正式 HEAD 加 EHABI 补丁）再建一棵 P 树，只增加本原型补丁。**对照组用 E 树的 `ld.lld`**，这样唯一变量就是原型补丁。本次链接都不使用 ICF，EHABI 补丁对两组输出没有影响。
2. **最小改动：**
   - 改动位置在 `lld/ELF` 内。条件是：本次链接存在 bitcode 输入，且符号名属于目标的 runtime libcall 集合（与 `Driver.cpp` 中 `lto::LTO::getRuntimeLibcallSymbols(TT)` 的集合一致）；
   - 满足条件时，不让共享库定义覆盖来自**原生归档成员**的 Lazy 定义，使 LTO 后端新生成的引用从归档提取，行为与原生构建一致；
   - 不进行 LTO 前的急切提取（上游注释特别指出，急切提取会带来 `__sync_*` 的 `.init_array` 副作用）；
   - 非 libcall 符号、没有 bitcode 输入的链接、没有归档定义的情况，行为都保持不变。
3. **测试：**
   - 新增 lit 用例，覆盖三种情况：(a) libcall 优先使用归档定义；(b) 没有归档定义时仍绑定共享库；(c) 非 libcall 符号行为不变；
   - 跑新用例和完整 `check-lld`，计数与 E 树对照，**不允许出现新增 FAIL**。
4. **重链验证（只重链，不重建）：**
   - 对 GStreamer ThinLTO Candidate 根中全部 157 个 ELF：E 树 LLD 重放为 R0P，P 树 LLD 重放为 R1P；
   - 对 Dali3 ThinLTO 的 10 个 ELF 做同样处理；
   - R0P 与原 Candidate 产物不一致时，先记录差异及原因；
   - 统计：新增的 `__aeabi_*@GCC_3.5` 导入（期望趋近 0）、`R_ARM_JUMP_SLOT` 数、`.text`、ELF 字节、DT_NEEDED、导出与非 helper 导入（**必须不变**）、静态安全属性、`readelf --unwind` 能否解析；
   - **关键输出：** 用 R1P 与 GStreamer 原生 Baseline 相比，得到**扣除 helper 迁移后的真实 ThinLTO 效果**。
5. **产出：**
   - 报告写入 `experiments/lld_libcall_static_binding_prototype_2026_12_10/REPORT.md`，附补丁及其 SHA-256、lit 用例、计数和对比表；
   - 报告中明确写"本地原型，未评审，未提交上游，不改变当前平台配置"。
6. **停止条件：** 出现原型引起且无法解释的 `check-lld` FAIL，或任何非 helper 符号的绑定、导出、`DT_NEEDED` 发生变化。此时立即停止该任务，保留证据，不要扩大补丁范围去"修好"。

## T6（P2，限时 2 小时）镜像级 libgcc 除法 helper 普查

1. **输入：**
   - 现有 Baseline 1247737 镜像中已解出的 2,838 个 rootfs ELF。只用本地已有的解包结果；找不到时记为 BLOCKED，不要重新下载或解包整个镜像；
   - Baseline 构建根中实际的 GCC 14.2.0 `libgcc.a`。
2. **方法：**
   - 从 `libgcc.a` 中取出 `__udivsi3`、`__divsi3`、`__aeabi_uidivmod`、`__aeabi_idivmod`、`__udivmoddi4`、`__divmoddi4` 等 helper 的精确 `.text` 字节序列，考虑 Thumb/ARM 两种形式；
   - 只在 ELF 的可执行段中做精确匹配；
   - 另外统计动态导入这些 helper 的 ELF 数。
3. **输出：**
   - 含静态 32 位除法 helper 副本的 ELF 数，以及这些副本的总字节数（即硬件除法在平台范围可以消除的静态代码上限）；
   - 64 位 helper 的同类统计，单独列出（硬件除法消除不了它们）。
4. **限制：**
   - 不推断运行性能或 PSS；
   - 不作为 ISA 变更依据，ISA 变更仍需产品 CPU 合同；
   - **超过 2 小时就停止**，交付已经得到的部分结果并写明覆盖范围。
5. **产出：** `experiments/hwdiv_helper_census_2026_12_10/REPORT.md`。

## T7（最后执行）夜间结果汇总，供 PM 审核

1. 写 `experiments/overnight_2026_12_10/SUMMARY.md`，每项任务一行，包含：
   - 状态和提交 SHA；
   - 关键数字（保留原口径，不同实验的数字不能相加）；
   - 证据路径；
   - 尚未通过的门禁；
   - 建议的下一步。
2. 单独列出**建议**对 `TECH_MATRIX_15.md`、`DELIVERY_MATRIX.md`、`HQ_SUMMARY_ZH_EN.md` 做的修改，写成待审 diff 文本。**不要直接修改这三个文件**，由 PM 审核后再更新。
3. 最后一次提交，然后打印本地 HEAD 与远端 main 的 SHA，确认二者一致。
