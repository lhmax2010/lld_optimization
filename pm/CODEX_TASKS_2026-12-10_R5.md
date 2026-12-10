# Codex 任务书 R5（2026-12-10，全部离线）

背景：真机仍未到位，RT2 继续暂停。本批全部离线，不需要 GBS 认证。目标有两个：
- 把共享 helper 推进到产品化形态，即 Clang 驱动选项；
- 为"运行时内存"和更多编译、链接开关找到可量化的杠杆。

## 通用约束

- 不连接任何设备，不刷机，不启动 GBS 或 QuickBuild，不提交 Gerrit 或上游。
- 不使用 `-Oz`、MLGO、Orderfile。
- 重型构建和解包放在 NVMe 上。
- 公开仓库不写设备地址、内部主机路径、凭据或内部源码；原始日志留在本地，只提交摘要、脚本和哈希。
- 每个任务单独写报告，状态只用 PASS/PARTIAL/FAIL/BLOCKED，并写明证据等级（E0–E5）。
- 任何重链在采信前，R0 必须复现原始 SHA；不一致的样本排除并计数。
- 静态字节不得写成 PSS；不同口径的数字不得相加。
- 按 P0 → P1 → P2 的顺序执行。时间不够可以跳过 P2，但要在 SUMMARY 中写明。
- 每完成一个任务就提交并推送一次。不修改 HQ 汇报和矩阵，修改建议写在报告末尾。
- **门槛有歧义或者无法按字面执行时：** 先写明判断依据，再按最接近任务意图的方式执行，并在报告中单列"门槛解释"一节。只有当这样做会改变实验的变量或机制时，才停下来等 PM 决定。

## C1（P0，约 4 小时）共享 helper 的 Clang 驱动选项原型

背景：G2r3 证明，在驱动程序生成的第一个 `-lgcc` 之前插入 `--push-state --as-needed -lgcc_s --pop-state`，可以在包构建中得到与 D6b 相同的体积，同时保持 `DT_NEEDED` 的集合和顺序。研究阶段用的是 shim，产品形态应该是驱动选项。

1. **实现（本地 Clang 22.1.8 源码）：**
   - 新增一个驱动选项，名称由你提出，并说明理由，例如 `-fshared-libgcc-helpers`；
   - 只在同时满足以下条件时生效：动态链接、runtime 库是 libgcc、没有 `-static` / `-static-libgcc` / `-nostdlib` / `-nodefaultlibs`；
   - 生效时，在 `AddLibgcc` 生成的第一个 `-lgcc` 之前插入 `--push-state --as-needed -lgcc_s --pop-state`；
   - 默认关闭，不加选项时驱动的输出必须与原来完全相同。
2. **驱动测试：**
   - 新增 `clang/test/Driver` lit 测试，用 `-###` 加 FileCheck，覆盖：选项开启、关闭、`-static`、`-static-libgcc`、`-nostdlib`、`--rtlib=compiler-rt` 以及非 ARM 目标；
   - 运行 `clang/test/Driver` 全部测试，与未打补丁的同一源码对比通过、失败和不支持的数量。
3. **等价性验证：** 对 G2r3 的 5 个预检目标：
   - 用已保存的 Clang 驱动最终链接命令加新选项和 `-###`，得到 LLD argv；
   - 用原版 LLD 22.1.8 重链；
   - 要求 R0 SHA 一致，并且新选项产物与 O1 R1 **逐字节一致**；如果不一致，`.text`、PT_LOAD、动态导入、`DT_NEEDED` 顺序都要一致，并说明原因。
4. **只构建 Clang**，不打包、不替换系统或 GBS 中的工具链。补丁只放在实验目录。

输出：`experiments/clang_shared_libgcc_option_2026_12_10/REPORT.md`，附补丁、lit 文件和 CSV。

## M1（P0，约 3 小时）重定位造成的脏页普查（运行时内存杠杆）

背景：RT1 显示，Idle 时 ELF 映射的 Private Dirty 约 44 MB，占 16.4%。其中 Chromium impl 的脏页大部分落在重定位写入的 RELRO 区域。但这个比例只在 5 个 SHA 匹配的 ELF 上得到了证实。

1. **静态普查：** 在 Baseline 1247737 rootfs（2,837 个 ELF，SHA 已核验）上，对每个 ELF 计算：
   - 可写 PT_LOAD（含 RELRO）占多少个 4 KiB 页；
   - 其中至少含一个动态重定位目标的页数，含 RELR 覆盖的位置。按重定位类别分别统计：RELATIVE/RELR、GLOB_DAT/ABS32 等符号重定位、JUMP_SLOT；
   - `.data` 和 `.bss` 分别占多少页。
   - 定义：含重定位目标的页，就是加载时**必然**被写脏的页的下限。
2. **与 G0 对照：**
   - 在 SHA 匹配的 ELF 上（至少包括 RT1 中的 5 个），比较"必然脏页 × 映射该 ELF 的进程数"与 G0 实测的 Private Dirty，判断这个下限能解释多少；
   - SHA 不匹配的 ELF 只按路径列出，标为 UNMATCHED，不参与验证。
3. **全镜像估算：** 用 G0 中各路径的映射进程数加权，估算重定位造成的 Private Dirty 下限，分别列出 SHA 匹配和不匹配的部分。
4. **杠杆映射：** 按重定位类别说明对应的手段及其作用边界：
   - 符号重定位：`-Bsymbolic-functions`、`-fno-semantic-interposition`、可见性；
   - RELATIVE：只能靠减少数据中的指针，例如 C++ relative vtables，或把需要重定位的数据集中放置；
   - 给出每类手段可以减少的页数上限。
   - Chromium 使用自带 LLD，相关项单独列出，不计入 Tizen LLD 的收益。

输出：`experiments/reloc_dirty_page_census_2026_12_10/REPORT.md`，附 CSV。证据等级：静态部分 E1；与 G0 的对照按匹配情况标注。

## B1（P1，约 3 小时）`-Bsymbolic-functions` 的 GStreamer 精确复现重链

1. 对 GStreamer 的 157 个 ELF，用已保存的精确复现输入，在原链接命令中只加 `-Wl,-Bsymbolic-functions`，插入位置与 D6 相同。要求 R0 先复现原始 SHA。
2. **度量：**
   - `.text`、PT_LOAD、`.rel.dyn`、`.rel.plt`、`.got`、`.got.plt`；
   - JUMP_SLOT 和 GLOB_DAT 的数量；
   - 动态重定位所在的可写页数，口径与 M1 相同。
3. **ABI：** 比较导出符号、SONAME、`DT_NEEDED` 和安全标志。列出所有"本来可以被插桩（interposition）、现在不能"的导出函数，例如被其他 ELF 定义同名符号的函数。
4. **风险说明：** GStreamer 内部是否有依赖同名符号被替换（interposition）的用法，例如插件之间定义同名函数。如果能静态识别，也说明 `LD_PRELOAD` 调试工具受到的影响。
5. **不做 GBS。** 结论只作为是否值得做包级 A/B 的依据。

输出：`experiments/gstreamer_bsymbolic_relink_2026_12_10/REPORT.md`，附 CSV。

## A1（P1，约 2 小时）ARM/Thumb 模式与残留节普查

1. 在 D7 已有"ARM 模式导出函数"统计的基础上，对全镜像统计 ARM（A32）模式代码的规模，并区分来源：
   - 手写汇编：例如 OpenBLAS kernel；查看源码包中的 `.S` 文件，或用 `.ARM.attributes` 和映射符号（若有）判断；
   - 编译器以 `-marm` 生成；从已保存的构建日志中查找 `-marm`。
   - 只有编译器生成的那部分，才可能通过改为 Thumb-2 缩小体积。
2. **残留节普查：** 统计 rootfs ELF 中非 ALLOC 节的字节，例如 `.comment`、`.ARM.attributes`、`.gnu_debuglink`、未剥离的 `.symtab`/`.strtab`、`.note.*`，以及节头表，按包列出前 20 名。
3. **构建参数检查：** 从已保存的构建日志和宏中确认 `--fix-cortex-a8`、`-mfix-cortex-a8` 是否开启（LLD 中这个选项会插入补丁代码），并估算影响范围。只写事实，不做 A/B。

输出：`experiments/arm_mode_residual_census_2026_12_10/REPORT.md`，附 CSV。

## D1（P2，约 3 小时）跨库重复代码的字节级证明

背景：D7 用同名导出符号估算 TFLite 两个库约有 4.6 MB 重复。这只是名字层面的证据。

1. 对 TFLite inference-engine 与 nnstreamer TFLite filter 这一对：逐个比较同名 FUNC 符号的函数体。比较时屏蔽掉重定位和 PC 相对地址造成的差异，统计完全相同、仅地址不同、实质不同三类的字节数。
2. 如果时间允许，对 gRPC 的 secure/unsecure 两个变体做同样的比较。
3. 从 RPM 元数据和 spec 中确认两者是否来自同一份源码、同一版本。
4. 结论只用于"是否值得请 owner 改为共享一个库"，不计算镜像收益。

输出：`experiments/cross_dso_duplicate_proof_2026_12_10/REPORT.md`，附 CSV。

## 汇总

全部完成后，写 `experiments/r5_2026_12_10/SUMMARY.md`，用一张表列出每个任务的状态、证据等级、关键数字、未测项和下一步。
