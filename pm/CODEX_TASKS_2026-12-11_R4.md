# Codex 任务书 R4（2026-12-11）

背景：R3 已审核（见 PM_HANDOVER "PM 审核记录 R3"）。板子仍不可用，RT2 继续暂停。

通用约束与 R3 相同：不连接设备，不刷机，不启动 QuickBuild，不提交 Gerrit 或上游；不使用 `-Oz`、MLGO、Orderfile；重型构建放在 NVMe 上；公开仓库不写设备地址、内部主机路径、凭据或内部源码；每个任务单独写报告，写明 PASS/PARTIAL/FAIL/BLOCKED 和证据等级；每完成一个任务就提交并推送一次；不修改 HQ 汇报和矩阵。

## A 组：离线，可以直接执行

### H1（P0，约 3 小时）EHABI ICF v2 加固

1. 在 v2 本地 LLD 上运行完整 `check-lld`，与同一源码不打 v2 补丁的结果对比，失败项逐一说明原因。
2. 补充 ARM lit 负例，每例都要求 **不折叠**：
   - extab 字节相同，但 typeinfo（R_ARM_TARGET2）目标不同；
   - extab 字节相同，但 personality 不同；
   - LSDA 内容不同；
   - extab 不在所在节的 0 偏移处；
   - 使用 RELA 形式的重定位。
3. ARM 异常运行测试，用 qemu-arm 用户态加已保存的目标 loader 和 libc：
   - 写一组小型 C++ 测试，包括：代码相同但 catch 类型不同的函数、代码与异常处理都相同的函数、通过 C 回调抛出的异常、`std::terminate` 路径、`pthread_cancel` 强制 unwind；
   - 用本地 Tizen Clang 编译，分别用原版 LLD、修复版和 v2 链接，均加 `--icf=safe`；
   - 对比三者的折叠情况和运行输出。期望结果：原版至少能复现一处异常处理错误（作为阳性对照），修复版和 v2 全部正确。
   - 不要使用任何内部源码。

输出：`experiments/ehabi_icf_v2_2026_12_11/HARDENING.md`，附 lit 补丁、测试源码和结果 CSV。

## B 组：需要用户在场完成 GBS 认证（用户已于 2026-12-11 同意）

两项共用的规则，与 D6b 相同：
- **Baseline** 复用已保存的 `gstreamer-1.24.11-42` 隔离 GBS 构建结果（32 个 RPM），不重建。
- **Candidate** 使用同一隔离入口；409 个依赖 NEVR 全部一致；`--threads=1`、`_smp_mflags -j1`；源码和其余文件逐字节相同。
- **认证：** 隔离入口需要管理员权限，由用户在终端输入密码。不得绕过或修改隔离方式，不保存、不记录密码。
- **单变量证明：** 用 `execve` 追踪实际执行的 argv，证明只有指定变化，并给出完整 spec diff。
- **度量口径与 D6b 相同：**
  - 157 个 payload ELF 的字节、`.text`、PT_LOAD、`.ARM.exidx`、`.ARM.extab`；
  - 主 RPM、13 个运行时 RPM、13 个 debuginfo RPM 和全部 32 个 RPM 的压缩后字节。
- **ABI 检查：** 导出符号、SONAME、`DT_NEEDED`（集合和顺序都要比）、RPM Requires、安全标志。
- **功能冒烟：** 复用 D6b 的隔离 QEMU 流程（WAV 管线 + `gst-inspect-1.0`），输出哈希与 Baseline 比对。
- **停止条件：**
  - 环境类错误允许修复后重试 1 次；
  - 编译或链接失败记为 FAIL，保留日志后停止，不调整其他参数；
  - 内存小于 10 GiB 时等待，最多 2 小时。
- G1 和 G2 分两次单独构建，不得合并成一个 Candidate。先做 G1，再做 G2。每项完成后提交并推送一次。
- 不修改 HQ 汇报和矩阵，修改建议写在报告末尾。

### G1（P0）GStreamer C 代码去掉 `-fexceptions`

背景：O3 发现 Tizen ARM 默认的 `%__optflags` 对 C 代码也加了 `-fexceptions`。GStreamer 的 C 库在"无 C++ 异常特征"的一类中。

1. **spec 唯一改动：** 只在 C 编译参数（CFLAGS）末尾追加 `-fno-exceptions`。C++ 的编译参数（CXXFLAGS）和链接参数必须保持不变。如果 spec 中 CXXFLAGS 是从 CFLAGS 派生的，要先处理好这一点，保证 C++ 编译的 argv 与 Baseline 完全相同。
2. **单变量证明：**
   - 所有 C 编译 argv 都只在末尾多了 `-fno-exceptions`；
   - C++ 编译 argv 全部与 Baseline 相同；
   - 链接 argv 全部与 Baseline 相同。
3. **额外度量：**
   - 每个 ELF 的 exidx 条目总数，按 CANTUNWIND、inline 和 extab 引用三类分别统计；
   - personality 符号（如 `__gcc_personality_v0`）的导入变化；
   - `.text` 的变化，因为去掉 cleanup landing pad 也可能缩小代码；
   - `libgstreamer-1.0.so` 单独列一行。
4. **backtrace 检查（QEMU）：**
   - 自写一个小 C 程序链接 `libgstreamer-1.0`，用 `gst_debug_add_log_function` 注册一个回调；
   - 回调中调用 glibc 的 `backtrace()`，记录栈帧数和每一帧所在的模块；
   - 程序触发一条 GStreamer 调试日志，使调用链穿过 libgstreamer 的内部函数；
   - 比较 Baseline 与 Candidate 的帧数和模块序列。如果 Candidate 的回溯在 libgstreamer 内截断，要明确写出来，这是该方向的主要代价。
5. **风险说明：**
   - GLib 的 `g_autoptr` / `g_autofree` 依赖 `cleanup` 属性。去掉 `-fexceptions` 后，C++ 异常或 `pthread_cancel` 强制 unwind 穿过这些 C 帧时，cleanup 不会执行；
   - 统计 GStreamer 源码中这类用法的数量，并说明 GStreamer 是否有 C++ 插件可能把异常抛过 C 帧。

输出：`experiments/gstreamer_no_c_exceptions_2026_12_11/REPORT.md`，附 CSV、JSON、spec diff 和测试源码。

### G2（P0）共享 helper 的末尾注入：spec 级实现

背景：O1 证明，`-lgcc_s` 放在驱动程序添加的第一个 `-lgcc` 之前时，`DT_NEEDED` 顺序不变。但 spec 的 `LDFLAGS` 会被 Meson 放在库列表之前。

**方案（研究用途）：libgcc shim**

1. 在构建目录内创建一个私有目录，放一个名为 `libgcc.a` 的 LLD 链接脚本，内容为：
   `INPUT(AS_NEEDED(-lgcc_s) <真实 libgcc.a 的绝对路径>)`
   真实路径从 D6b 的 `execve` 记录中确认。
2. spec 唯一改动：在 `LDFLAGS` 中加入 `-L<shim 目录>`，并在 `%build` 中生成这个 shim 文件。不加 `-lgcc_s` 参数。
3. **预检（GBS 之前，离线完成）：** 用已保存的精确复现输入，对至少 5 个 ELF（其中包括 `libgstreamer-1.0`）做重链。要求：
   - R0 与原始 SHA 一致；
   - 结果的 `.text`、PT_LOAD、helper 导入、`DT_NEEDED` 顺序都与 O1 的 R1 相同；
   - 预检不通过就停止，记为 BLOCKED，不要尝试其他未经 PM 批准的方式。
4. **单变量证明：**
   - 编译 argv 全部与 Baseline 相同；
   - 链接 argv 只多了 `-L<shim 目录>`；
   - 链接时实际读取的是 shim（用 LLD `--trace` 或 `--why-extract` 在一个 ELF 上证明）。
5. **通过标准：**
   - 157 个 ELF 的 `.text`、PT_LOAD、helper 导入数与 D6b 的 Candidate 一致；
   - `DT_NEEDED` 的集合和**顺序**都与 Baseline 一致；
   - QEMU 冒烟输出的哈希与 Baseline 一致。
6. **工具链形态（只写调研结论，不改工具链包）：** 说明正式产品化时，在 Clang 驱动程序中加一个选项（在第一个 `-lgcc` 前插入 `--as-needed -lgcc_s`）是否比 shim 更合适，指出需要修改的 Clang 源文件和函数，并估计改动的规模。

输出：`experiments/shared_runtime_helpers_2026_12_10/G2_TAIL_INJECTION.md`，附 CSV 和 spec diff。

### G2r（P0，重试 G2；PM 更正，2026-12-11）

**PM 更正：** G2 的 BLOCKED 是假阴性，原因是任务书没有写清预检时 `-L` 应该放在哪里。预检把 `-L/var/tmp/shim` 直接插入了 **LLD argv** 中 `--push-state` 的位置，那里在驱动程序生成的 GCC `-L` 之后。但实际 GBS 中，`-L` 是通过 `LDFLAGS` 交给 **Clang 驱动程序**的，驱动程序会先输出用户的 `-L`，再输出工具链的 `-L`。见 `clang/lib/Driver/ToolChains/Gnu.cpp` 中 `gnutools::Linker::ConstructJob` 的第 438 行 `addAllArgs(OPT_L, OPT_u)` 和第 440 行 `AddFilePathLibArgs`。

1. **预检重做（离线）：** 不要手工拼 LLD argv。对同样 5 个目标，在同一个只读 build root 中，用已保存的 **Clang 驱动程序**最终链接命令，按 spec 的方式追加 `-L<shim 目录>`，再加 `-###`，取得驱动程序实际生成的 LLD argv。然后用这条 argv 重链。
   - 如果没有保存 Clang 驱动程序这一层的链接命令：就把 `-L<shim 目录>` 插在 LLD argv 中第一个由驱动程序生成的工具链 `-L` 之前，并在报告中说明依据是上面引用的 Clang 源码。
2. **预检通过标准（5/5）：**
   - LLD `--trace` 显示读取了 shim；
   - `.text`、PT_LOAD、动态导入与 O1 的 R1 一致；
   - `DT_NEEDED` 顺序与 Baseline 一致。
3. **预检通过后：** 按 G2 原第 4–5 条做 GBS 构建、单变量证明、157 个 ELF 的对比和 QEMU 冒烟。用户会在场完成认证。
4. **预检仍不通过：** 记为 BLOCKED 并停止，写明 LLD trace 中实际被选中的 `libgcc.a` 路径和 `-L` 顺序。
5. 输出追加到 `G2_TAIL_INJECTION.md`，新加一节"G2r"，保留原 BLOCKED 记录。

### G2r2（P0，PM 批准修改 shim 内容，2026-12-10）

**PM 判断：** G2r 的诊断成立。目标环境中的 `libgcc_s.so` 是链接脚本 `GROUP ( libgcc_s.so.1 -lgcc )`。shim 里的 `-lgcc_s` 会经由这个脚本再找 `-lgcc`；而 shim 目录排在最前面，这个 `-lgcc` 又找回 shim，形成递归，链接器崩溃退出（139）。

**批准的修改（只改 shim 内容，其余与 G2/G2r 相同）：**
- shim 内容改为 `INPUT(AS_NEEDED(<目标 build root 中 libgcc_s.so.1 的绝对路径>) <真实 libgcc.a 的绝对路径>)`。
- 不再使用 `-lgcc_s`，所以不会经过 `libgcc_s.so` 脚本，也就不会递归。
- 等价性：D6b 的 `-lgcc_s` 展开后，本来也是先加载 `libgcc_s.so.1`，再加载 `libgcc.a`；`DT_NEEDED` 中记录的名字由 SONAME 决定，仍是 `libgcc_s.so.1`。

1. **路径确认：** 两个绝对路径都从已保存的 LLD trace 或 build root 中确认，并在报告中写明。
2. **预检：** 按 G2r 的方法，对 5 个目标逐一用 Clang 驱动的 `-###` 生成 LLD argv 后重链。通过标准不变，5/5 都要满足：
   - LLD `--trace` 显示读取了 shim；
   - `.text`、PT_LOAD、动态导入与 O1 的 R1 一致；
   - `DT_NEEDED` 顺序与 Baseline 一致。
3. **预检通过后：** 按 G2 第 4–5 条做 GBS 构建、单变量证明、157 个 ELF 的对比和 QEMU 冒烟。用户会在场完成认证。
4. **预检仍不通过：** 记为 BLOCKED 并停止，不再自行尝试其他修改。
5. 结果追加到 `G2_TAIL_INJECTION.md` 的新一节"G2r2"，保留 G2 和 G2r 的记录。

### G2r3（P0，PM 更换"shim 被读取"的门槛，2026-12-10）

**PM 判断：** G2r2 在 libgstreamer 上的结果是：R0 与原产物 SHA 一致；只多加 shim `-L` 的重链结果 SHA 为 `3eaaa625…`，与 O1 R1 **逐字节一致**，而与 R0（`cfa1e0ee…`）不同。两次链接只差这一个 `-L`，所以 shim 已经生效。LLD 的 `--trace` 只列出链接脚本展开后的输入，不列出链接脚本本身。原门槛"`--trace` 显示 shim 路径"是 PM 写错了，现作废。

**新的"shim 生效"判据（每个目标都要满足）：**
- Candidate 与 R0 的 SHA 不同；
- Candidate 的 SHA 与 O1 R1 完全相同。如果不完全相同，则 `.text`、PT_LOAD、动态导入都与 O1 R1 一致，并说明不同的原因。

文件打开记录（例如 `strace -e trace=openat` 中出现 shim 路径）可以作为补充证据，但不作为门槛。

**通过标准：**
- libgstreamer 已满足新判据，计为 1/5，不需要重做；
- 其余 4 个目标按新判据完成预检，另需 R0 SHA 一致、`DT_NEEDED` 顺序与 Baseline 一致；
- 共 5/5 通过后，按 G2 第 4–5 条做 GBS 构建。用户会在场完成认证。
- GBS 阶段的"shim 生效"判据：157 个 ELF 的 `.text`、PT_LOAD、helper 导入数与 D6b Candidate 一致。

**停止规则不变：** 预检不通过就记为 BLOCKED 并停止。结果追加到 `G2_TAIL_INJECTION.md` 的新一节"G2r3"。
