# Codex 任务书 R3（2026-12-11，全部离线）

背景：板子暂不可用，RT2（真机）**暂停**，不得连接任何设备。本批只用本机已有数据、已保存的精确复现链接输入和本地工具链。目标是在周五汇报前把更多方向从"想法"推进到"有数据"。

## 通用约束

- 不连接任何设备，不刷机，不启动 GBS（GBS 需要用户在场认证），不启动 QuickBuild，不提交 Gerrit 或上游。
- 不使用 `-Oz`、MLGO、Orderfile。
- 重型构建和解包放在 NVMe 上。
- 公开仓库不写入设备地址、内部主机路径、凭据或内部源码；原始日志留在本地，只提交摘要、脚本和哈希。
- 每个任务单独写报告，状态只用 PASS / PARTIAL / FAIL / BLOCKED，并写明证据等级（E0–E5）。
- 任何重链候选在采信前都要先让 R0 复现原始 SHA；R0 不一致的样本一律排除，并计数。
- 静态字节不等于 PSS，报告中不得把两者混用。
- 按 P0 → P1 → P2 的顺序执行；时间不够时可以跳过 P2，但要在 SUMMARY 中写明。
- 每完成一个任务就提交并推送一次，提交信息说明任务编号。

## RT1（P0，约 2 小时）运行时内存拆分与杠杆映射

按 [CODEX_TASKS_2026-12-11_RUNTIME.md](CODEX_TASKS_2026-12-11_RUNTIME.md) 中的 RT1 执行，内容不变。RT2 暂停。

## O1（P0，约 1.5 小时）保持 `DT_NEEDED` 顺序的共享 helper 注入

D6b 发现：`LDFLAGS` 被 Meson 放在库列表之前，导致 157/157 个 ELF 的 `DT_NEEDED` 顺序改变（`libgcc_s` 排到最前）。

1. 用 D6 R1 已保存的重链结果，统计其 `DT_NEEDED` 顺序与 Baseline 是否一致。D6 R1 把参数插在驱动程序添加的 `-lgcc` 之前，也就是链接行末尾。
2. 若 R1 的顺序已经与 Baseline 一致：在报告中说明末尾注入可以同时保持体积收益和原有顺序，并核对 `.text`、PT_LOAD、helper 导入数与 D6b 相同。
3. 若不一致：用精确复现重链 157 个 ELF，把参数放在链接行最末尾，要求 157/157 R0 一致，并给出顺序、体积和导入的对比。
4. 调研包级别和工具链级别可以把参数放到末尾的注入方式，各列出优缺点，并标明哪些方式需要改 Clang 驱动程序。候选方式例如：Clang 驱动程序为 `-lgcc` 之前补充 `--as-needed -lgcc_s`、Clang 配置文件、Meson 的链接参数位置、spec 宏。只写调研结论，不改工具链包。

输出：`experiments/shared_runtime_helpers_2026_12_10/DT_NEEDED_ORDER.md`，附 CSV。

## O2（P1，约 4 小时）EHABI 感知 ICF v2 本地原型

背景：D1/D2 表明，修复版 ICF 一律不折叠带 `.ARM.extab` 的函数，结果 Dali3 只保留了 60.5% 的 `.text` 收益。原版折叠的 3,101 个 Dali3 节中，只有 77 个的 unwind 信息真正不同。

1. 在本地 LLD（基于 EHABI 修复补丁）上实现 v2：两个函数各自的 `.ARM.extab` 内容（含 personality 引用和重定位目标）完全相同时允许折叠，不同时继续阻止。比较规则与 D2 审计脚本 `icf_input_ehabi_audit.py` 保持一致。
2. 用 D1 的同一批 169 个输入重链 GStreamer 和 Dali3，对比三方：原版 LLD、修复版、v2。
3. 正确性判据：对 v2 的每一处折叠运行 D2 审计脚本，要求 DIFFERENT = 0；D2 的 5 个正样本自测仍须通过。
4. 报告收益恢复率：v2 相对原版保留多少 `.text` 收益，并与修复版的 98.1% / 60.5% 对比。
5. 补丁只保存在研究仓库的实验目录中，不提交评审。

输出：`experiments/ehabi_icf_v2_2026_12_11/REPORT.md`，附补丁、CSV 和审计结果。

## O3（P1，约 2 小时）unwind 表缩减的普查

背景：D7 统计到 `.ARM.exidx` + `.ARM.extab` 共 22.9 MB，占 rootfs ELF 的 3.6%。

1. 在 D4/D7 已解包的 rootfs 上，按以下条件把 ELF 分成"纯 C"和"C++/含异常"两类：是否导入 `__gxx_personality_v0`、`__cxa_*`、`_Unwind_RaiseException`；是否依赖 libstdc++；extab 中引用了哪些 personality。分别汇总两类的 exidx 和 extab 字节。
2. 从仓库中已有的 Tizen 默认编译参数证据，确认 unwind 表是由哪个选项产生的（`-funwind-tables`、`-fasynchronous-unwind-tables` 或 `-fexceptions`），并列出证据出处。
3. 列出依赖 exidx 的运行时使用者，例如崩溃转储、backtrace、`pthread_cancel`、C++ 异常穿过 C 回调。逐项判断：去掉 unwind 表后，这个使用者是否会失效。
4. 给出可缩减的上限（只算纯 C 的 ELF），以及下一步单包 A/B 的建议包和需要的参数。

输出：`experiments/unwind_table_census_2026_12_11/REPORT.md`，附 CSV。证据等级为 E1。

## O4（P2，约 2 小时）动态符号表：静态库符号外泄普查

背景：`.dynsym` + `.dynstr` 共 64.1 MB，其中 48.6 MB 是没有任何直接导入者的导出。

1. 在 D7 的数据中，对导出最多的前 30 个 ELF，按命名空间和前缀识别"来自内嵌静态库的导出"，例如在非 absl 库中导出的 `absl::`、`google::protobuf::`、`grpc_`、`flatbuffers::` 符号。
2. 估算 LLD `--exclude-libs=ALL`（或版本脚本）可以去掉的 `.dynsym`、`.dynstr`、`.gnu.hash` 字节上限；对 C++ 库，另外估算 `-fvisibility-inlines-hidden` 能去掉的导出。
3. 标注风险：插件或 `dlsym` 是否依赖这些符号。
4. 本机有精确复现链接输入的组件中，若有带内嵌静态库的组件，可以做一次 `--exclude-libs=ALL` 重链 A/B（要求 R0 一致）；没有就只做普查。

输出：`experiments/dynsym_static_leak_2026_12_11/REPORT.md`。

## 汇总

全部完成后，写 `experiments/r3_2026_12_11/SUMMARY.md`，用一张表列出每个任务的状态、证据等级、关键数字、未测项和下一步。不要修改 HQ 汇报和矩阵，由 PM 审核后统一更新。
