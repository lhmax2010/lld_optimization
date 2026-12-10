# Codex 任务批次 2026-12-10 R2（PM：Claude Code）

**基线：** 研究仓库 main，需包含 PM 审核提交（夜间批次 `4820047` 之后）。
**PM 审核结论：** 见 [PM_HANDOVER.md](PM_HANDOVER.md) 中"PM 审核记录：夜间批次 T1–T7"一节。T1 到 T4 已采信。T5 新增一条结论：GStreamer ThinLTO 的 −107,556 B 基本全部来自 helper 迁移。汇报稿和矩阵已由 PM 更新，**本批任务不要修改它们**。
**目标：** D1 和 D2 是周五（2026-12-11）汇报需要的数据，必须先完成；D3 和 D4 是后续工作。
**执行顺序：** D1 → D2 → D3 → D4 → D5。共同约束、资源规则和无人值守规则沿用 [CODEX_TASKS_2026-12-10.md](CODEX_TASKS_2026-12-10.md)，包括：
- 用 `experiments/overnight_2026_12_10/` 的同类 `STATUS.json` 机制，本批写入 `experiments/r2_2026_12_10/STATUS.json`；
- 每项完成后提交并推送；
- 最多重试 1 次；
- 同一时间只跑一个重任务；
- 可用内存低于 8 GiB 时暂停。

---

## D1（P0，轻量，约 30 分钟）EHABI 修复的代价，以及真实组件中的错误折叠反例

**问题：** T2 只测了修复后的收益，没有在同一输入集合上测修复前的收益。HQ 和评审人员都会问两件事：修复让 ICF 少省了多少？真实组件里是否确实出现过错误折叠？

1. 复用 T2 的 harness（`relink_icf_postfix.py`）和同一批 169 个输入，R0 和 R1 不需要重跑。新增一组：
   - **R3**：原始 GBS LLD（SHA `16ca0f9b…`，即 T2 中 R0 用的 linker），使用保存的 argv，加 `--icf=safe --print-icf-sections`。
2. 单变量说明：T2 已证明 R0 与 R1 的 `.text` 和 PT_LOAD 完全相同，因此 R3−R0 与 R2−R1 可以在 `.text`、`.ARM.exidx`、`.ARM.extab`、PT_LOAD 这几项上比较。文件字节受 linker 版本字符串影响，单独标注。
3. 输出以下内容：
   - 修复前（R3−R0）和修复后（R2−R1）的各项差值，以及修复后保留了修复前收益的百分比；按 GStreamer 和 Dali3 分别列出，再列出变化最大的 5 个 ELF。
   - R3 中有、R2 中没有的折叠组，也就是被修复拦下的折叠。对这些组运行现有的 `icf_ehabi_audit.py`，统计 SAME 和 DIFFERENT 的数量。若有 DIFFERENT，给出前 5 个具体反例：函数名、personality/LSDA 或 unwind 描述的差异。**这是正式评审最有力的证据，必须如实记录**；若数量为 0，也照实写。
   - R2 中有、R3 中没有的折叠组，理论上应为 0，否则需要解释。
4. 产出：在 `experiments/safe_icf_postfix_components_2026_12_10/` 下追加 `FIX_COST_R3.md` 和 `fix-cost.csv`，不改动 T2 已有文件。
5. 结论措辞：只写组件级的静态结论，不推及镜像、PSS 或性能。

## D2（P0，中等，≤ 2 小时）输入级 EHABI 审计，覆盖全部折叠

**问题：** T2 只审计了 397 个具名折叠组，而实际 `.text` 移除共 101 + 2,454 处，未具名的折叠状态为 NOT_VERIFIED。

1. 新写一个输入级审计脚本 `experiments/r2_2026_12_10/icf_input_ehabi_audit.py`。思路：
   - 解析 R2（以及 D1 的 R3）的 `--print-icf-sections` 输出，得到每个折叠的"保留节 ← 被移除节"及各自的输入对象；对象如在归档中，取归档成员。
   - 在输入对象中找到每个 `.text.*` 节对应的 `.ARM.exidx.*` 条目：读取它的两个字及其重定位，判断是 inline unwind、`EXIDX_CANTUNWIND`，还是指向 `.ARM.extab.*`；若指向 extab，再比较 extab 内容字节、personality 重定位目标和 LSDA 引用。
   - 每一对给出一个分类：SAME、DIFFERENT、NO_EXIDX_BOTH、UNPARSEABLE，并给出原因。
2. 自测：
   - 用 D1 中 R3 的已知差异样本（若存在）作为正样本；
   - 用 T2 已判为 SAME 的具名组作为负样本，两种方法的结果必须一致；
   - 以上自测都通过后，才采信全量结果。
3. 覆盖率：报告"已审计折叠数 / `--print-icf-sections` 中的全部 `.text` 移除数"，目标为 100%；UNPARSEABLE 逐条列出原因。
4. 判定：
   - R2 全部为 SAME 或 NO_EXIDX_BOTH：T2 的"未具名折叠 NOT_VERIFIED"可以升级为"静态 EHABI 描述一致（输入级全覆盖）"。真实异常行为仍为 NOT_TESTED。
   - R2 出现任何 DIFFERENT：记为 **FAIL**，停止 D2 之后的 ICF 相关结论，给出反例，并提醒 PM 这意味着 EHABI 补丁可能有遗漏。
5. 产出：`experiments/r2_2026_12_10/EHABI_INPUT_AUDIT.md`、脚本、汇总 CSV。

## D3（P1，重任务，约 2 小时）libcall 原型 v2：覆盖传递依赖

**背景：**
- T5 原型只保护 LLVM runtime-libcall 名单里的符号。被提取出来的 `libgcc.a` 成员会再引用 `__udivmoddi4`、`__aeabi_ldiv0`、`__aeabi_idiv0`，这些符号仍由 `libgcc_s` 的共享定义提供，因此新增了 265 个动态导入。
- 原生构建的 helper 导入共 278 个。
- 上游参考：LLVM issue 127284 和上游测试 `lld/test/ELF/lto/arm-rtlibcall.ll`。它们解决的是 compiler-rt 本身为 bitcode 的情况，和本问题不同。v2 不得破坏这个测试；若 22.1.8 中没有这个测试，记录下来即可，不必移植。

1. 设计（可以比这里写的更窄，但要说明理由）：
   - 当链接中存在 bitcode 输入、某个原生**归档**至少提供了一个 LLVM runtime-libcall 定义时，把这个归档视为 runtime 归档；
   - runtime 归档内的 Lazy 定义，优先于共享库中的同名定义；
   - 仍然不急切提取成员；
   - 没有 bitcode 的链接，以及非 runtime 归档，走原有路径。
2. 在新的 P2 树中实现：P2 = E 树 + v2 补丁，不覆盖 T5 的 P 树。lit 用例在 T5 的基础上增加：
   - 传递依赖（成员 A 被提取后，引用同一归档中的 B，而共享库也定义了 B）；
   - 非 runtime 归档不受影响；
   - 无 bitcode 的链接不受影响。
   然后跑完整的 `check-lld`。
3. 用 T5 的 harness 重链 157 个 GStreamer ELF。E 组沿用 T5 的结果，不重跑；P2 是唯一变量。逐 ELF 比较 P2 与**原生 Baseline** 的 helper 导入集合，目标是完全一致；不一致的逐条列出。T5 发现的那 8 个原生构建本来就有的动态导入，单独说明。
4. 报告中写明：
   - **P2 相对原生的 `.text`、PT_LOAD 和 ELF 字节**，即排除 helper 迁移后的 GStreamer ThinLTO 真实体积效果；
   - 同一口径下 P 与 P2 的对比。
5. 结论仍为"本地原型，未评审，未提交上游"。P2 的推广建议只能写 GO_FOR_REVIEW_PREP 或 NO-GO，不能写 GO。
6. 产出：`experiments/lld_libcall_static_binding_prototype_2026_12_10/V2_REPORT.md`，以及补丁、lit 用例、CSV。不改动 T5 已有文件。

## D4（P2，限时 2 小时）镜像 helper 普查（恢复 T6）

**PM 授权：** 夜间批次中"不要解包"是 PM 任务书自己加的限制，现在解除。允许把本地**已有的** Baseline 1247737 压缩包（不重新下载）隔离解包到 NVMe scratch。规则如下：
- 解包前先校验压缩包 SHA-256：`3a47ea9c7ea05c3f9756ecd265694996a04cc52e23e269c1f0ff93f46c536207`；
- 只使用用户态工具，例如 `tar`、`debugfs -R rdump`、`e2tools`、`7z`；不 mount，不使用 sudo，不改系统配置；
- 开始前确认 NVMe 剩余空间 ≥ 30 GiB，解包后仍要 ≥ 20 GiB，否则记为 BLOCKED；
- 解包结果只放在本地 scratch，不提交。

1. 校验：解包得到的 rootfs ELF 路径集合必须与现有 inventory 一致（2,838 个）。
2. 普查对象：`libgcc.a`（SHA `da79f0c5…`）中的除法和整数/浮点转换 helper 成员，与 T3 使用的成员一致，另加 T3 中出现过的 `__aeabi_*l2d`、`d2lz` 等转换类成员。
   - 无重定位的成员：在可执行 PT_LOAD 中做精确字节匹配；
   - 有重定位的成员：把重定位位置的字节遮蔽后再匹配（"重定位遮蔽匹配"），并报告误报控制方法。
   - 同时统计每个 ELF 动态导入的 helper。
3. 输出：
   - 含静态 helper 副本的 ELF 数和总字节，分 32 位除法、64 位除法、转换类三组；
   - 动态导入覆盖情况；
   - 两个上限：硬件除法能消除的 32 位除法 helper 字节上限；helper 全部改为共享绑定时可去重的字节上限。
   两个都只是静态上限，不推及 ISA 覆盖、PSS 或性能。
4. 超过 2 小时就停在当前进度，报告已完成部分，并标记 PARTIAL。
5. 产出：更新 `experiments/hwdiv_helper_census_2026_12_10/REPORT.md` 的结果部分（保留 BLOCKED 历史记录），以及脚本和汇总 CSV。

## D5 汇总

生成 `experiments/r2_2026_12_10/SUMMARY.md`：每个任务一行，写明状态、提交、关键数字和剩余门槛，并单独列出建议对矩阵和 HQ 汇报稿做的修改。**不要直接修改** `TECH_MATRIX_15.md`、`DELIVERY_MATRIX.md`、`HQ_SUMMARY_ZH_EN.md`。最后核对本地 HEAD 与远端一致。

---

## 追加（2026-12-10，PM）：项目阶段调整与 D6

**阶段调整（用户决定）：** 当前处于研究阶段，目标是找出所有对 Tizen 轻量化有效的方法，**暂不正式提交任何补丁**。验证方式以包级构建（GBS）或只重链为主；只有确实需要镜像级数字时，才由用户上传到 sandbox 做镜像编译。
**新执行顺序：** D1 → D2 → **D6** → D4 → D3 → D5。D3 降为可选：它只用于精确量化 ThinLTO 的真实体积效果，而目前已经知道该效果不是缩小。如果 D3 已经在运行，跑完即可，不必中断。

## D6（P0，周五用）新的轻量化方法：运行库 helper 改为共享调用

**背景：**
- T3/T5 发现：原生构建会把 `libgcc.a` 的除法和类型转换 helper 静态复制进**每一个** DSO；ThinLTO 产物里同样的 helper 改为从 `libgcc_s.so.1` 动态调用，因此 GStreamer 的 157 个 ELF 少了约 107 KB。
- 这本身就是一个**独立于 ThinLTO 的去重方法**：GStreamer 157/157 个 ELF 原本就依赖 `libgcc_s`，所以改为共享调用不会新增库依赖，只增加 `GCC_*` 版本导入和 PLT 调用。
- 这不属于 `-Oz`、MLGO 或 Orderfile 方案。

**单一变量：** 在原生构建的链接参数中、编译器驱动自动追加的 `-lgcc` 之前，加入 `--push-state --as-needed -lgcc_s --pop-state`。对应的 GBS 写法是在 LDFLAGS 末尾追加 `-Wl,--push-state,--as-needed,-lgcc_s,--pop-state`。原理：`libgcc_s` 先于 `libgcc.a` 被读入，helper 引用就会绑定到共享定义，`libgcc.a` 成员不再被提取。

1. **只重链（先做，轻量）：**
   - 查找原生 Baseline GStreamer 已保存的最终链接 argv：`gstreamer_hwdiv_component` 用过 Core DSO 的那份，另外检查 Outliner/ThinLTO A/B 的 Baseline 构建根里是否保存了完整的链接 trace。
   - 对能找到 argv 的输出：先做 R0 复现，SHA 必须与原产物一致；再做 R1 = R0 + 上述参数。
   - 逐 ELF 统计以下各项：ELF 字节、`.text`、PT_LOAD、`.plt`、`.got`、`.rel.plt`、`.dynsym`、`.dynstr`、`.gnu.version_r`；helper 动态导入数；静态 `libgcc.a` 成员提取数（用 `--why-extract`）。
   - 必须检查：非 helper 的导入和导出、`DT_NEEDED`、SONAME 不变。若 R1 让某个 ELF **新增**了 `libgcc_s` 依赖，单独列出。
2. **包级 A/B（重链结果为净缩小时才做）：**
   - 用 GStreamer 1.24.11 已匹配的 409 依赖 GBS 根做一次 Candidate 构建，唯一变量就是上面的 LDFLAGS 追加；Baseline 复用已有构建，不重建。
   - 先从实际链接 argv 证明：这个参数位于驱动追加的 `-lgcc` 之前，且只多了这一处。
   - 输出：157 个 ELF 的合计字节、主 RPM 和 13 个运行 RPM 的压缩后字节、helper 导入数、静态 ABI 和安全检查结果。
   - 资源门禁同前：内存 ≥ 10 GiB；`--threads=1`；同一时间只跑一个重任务。
3. **结论边界：**
   - 这是静态体积结果；PLT 调用带来的性能代价、启动时多出的重定位、PSS 都记为 NOT_TESTED；
   - 运行时依赖 `libgcc_s` 的 `GCC_3.0`/`GCC_3.5` 版本，需在报告中列出并标记为 ABI 评审项；
   - D4 普查给出全镜像的静态上限后，在报告中引用该上限，但不得与 D6 的组件数字相加。
4. **产出：** `experiments/shared_runtime_helpers_2026_12_10/REPORT.md`，以及脚本、逐 ELF CSV 和哈希。

## D7（P0，只读，限时 2 小时；复用 D4 解开的 rootfs）全镜像体积归因普查

**目的：** 不靠经验去猜方向，而是用数据找出镜像里体积最大、又还没人处理的部分。PM 已经从现有 inventory 看到的线索：
- 2,837 个 rootfs ELF 合计 636 MB，其中 `.dynsym` + `.dynstr` 共 64 MB（10%）；`libgrpc.so` 10.9 MB 中有 3.99 MB 是动态符号表。
- `libinference-engine-tflite.so` 和 `libnnstreamer_filter_tensorflow2-lite.so` 各约 8.24 MB，`.text` 都约 6.30 MB，疑似各自静态嵌入了一份 TFLite。
- 未单独列出的节合计 70 MB（11%），尚未拆分。
- 小于 16 KB 的 ELF 有 937 个。

**全部是只读统计：** 不修改、不重建任何东西；所有数字都是静态上限，不能写成 PSS 或收益。

1. **全节拆分：** 统计每个 ELF 的全部节，汇总出全镜像 Top 20 节和 Top 30 包。重点拆分 `.ARM.exidx`、`.ARM.extab`、`.data.rel.ro`、`.gnu.version*`、`.gnu.hash`、`.plt`/`.got`，以及各段之间的填充。
2. **未被使用的导出：** 对每个 DSO，统计它定义并导出的符号中，没有被镜像内任何 ELF 导入的部分：个数，以及对应的 `.dynsym`/`.dynstr` 字节和符号自身的 `st_size` 合计；列出 Top 30。这里只能看到镜像内的直接链接，看不到 dlopen/dlsym、插件和 SDK 外部使用者，因此一律标注为"镜像内无直接消费者"，不得写成"可以安全删除"。
3. **同一份代码被多个 DSO 重复嵌入：** 按"定义并导出的同名 FUNC/OBJECT 符号"比较 DSO 两两之间的重合度。列出重合符号数 ≥ 500 的 DSO 对，以及重合符号的 `st_size` 合计。PM 已怀疑的 tflite、grpc/grpc_unsecure、openblas 两个变体，必须在结果中给出结论。
4. **ARM/Thumb 模式：** 按导出 FUNC 符号地址的最低位判断，统计每个 DSO 中 ARM 模式函数的字节占比，列出 ARM 模式代码最多的 Top 20。
5. **页对齐浪费：** 统计每个 PT_LOAD 向上取整到 4 KiB 后多出的字节，给出全镜像合计、小 DSO（< 16 KB）合计，以及每个 DSO 的 PT_LOAD 个数分布。
6. **产出：** `experiments/image_size_attribution_2026_12_10/REPORT.md`，以及脚本和汇总 CSV。最后附一张"候选方向表"：方向、涉及的 ELF/包、静态字节上限、证据、主要风险，按上限排序。

**新执行顺序：** D1 → D2 → D6 → D4 → **D7** → D3 → D5。

## D6b（P0，需要用户在场完成 GBS 认证）共享 helper 的 GStreamer RPM A/B

**PM 授权：**
- D6 重新链接中唯一的非 helper 变化，是 108 个 ELF 少了 `raise@GLIBC_2.4`。这个导入只来自 libgcc `_dvmd_lnx.o`（除零处理函数），改为共享后由 `libgcc_s` 提供，PM 判定为**预期变化，ABI 门槛视为通过**（见 PM_HANDOVER 中的 R2 审核记录）。
- 本次包级构建获准执行，仅作为研究产物，不提交评审。

1. **Baseline：** 复用已有的 `gstreamer-1.24.11-42.src.rpm` 隔离 GBS 构建结果（32 个 RPM），不重建。
2. **Candidate：**
   - 构建流程与 Machine Outliner A/B 完全一致：同一隔离入口、409 个依赖 NEVR 全部一致、`--threads=1`、`_smp_mflags -j1`、源码和其余文件逐字节相同；
   - spec 唯一改动：在 LDFLAGS 末尾追加 `-Wl,--push-state,--as-needed,-lgcc_s,--pop-state`；
   - 提交前给出完整 spec diff。
3. **认证：** 隔离入口需要管理员权限，由用户在终端里输入密码。不得绕过或修改隔离方式；不保存、不记录密码。
4. **构建后先证明单变量：**
   - 实际编译 argv 全部与 Baseline 相同；
   - 所有 `ld.lld` argv 只多了这一组参数，且位于驱动追加的 `-lgcc` 之前；
   - 157 个 ELF 的 helper 绑定结果与 D6 的 R1 一致：helper 改为动态导入、无新增 `DT_NEEDED`、导出不变、非 helper 导入只少了 `raise`。
5. **度量：** 与 Outliner 报告同口径：
   - 157 个 RPM payload ELF 的字节、`.text`、PT_LOAD；
   - 主 RPM、13 个运行时 RPM、13 个 debuginfo RPM 和全部 32 个 RPM 的**压缩后**字节；
   - 主 RPM 的未压缩 cpio 字节。
6. **功能冒烟：** 复用 `experiments/gstreamer_outliner_rpm/smoke_candidate.sh` 的隔离 QEMU 流程（WAV→44.1 kHz mono S16LE，以及 `gst-inspect-1.0`），输出哈希必须与 Baseline 一致。QEMU 结果不代表 ARM 性能。
7. **停止条件：**
   - 环境搭建类错误（例如源码未就位）允许修复后重试 1 次；
   - 编译或链接失败则记为 FAIL，保留日志后停止，不调整其他参数；
   - 内存 < 10 GiB 时等待，最多 2 小时。
8. **产出：** 在 `experiments/shared_runtime_helpers_2026_12_10/` 下新增 `RPM_AB.md` 及汇总 CSV/JSON；结论只写组件静态结果。不修改 `TECH_MATRIX_15.md`、`DELIVERY_MATRIX.md`、`HQ_SUMMARY_ZH_EN.md`，修改建议写进报告末尾。完成后提交、推送，并核对本地 HEAD 与远端一致。
