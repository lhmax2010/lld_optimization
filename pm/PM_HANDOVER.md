# LLVM/LLD 轻量化研发交接

更新时间：2026-12-09（America/Los_Angeles），PM 交接后更新。目标产品是 TV Tizen；当前构建、镜像与运行验证平台是 **RPi4 Tizen headed ARMv7l**。TV 产品尚未完成 LLD 适配。所有现有量化收益只适用于各自的 RPi4 或受控 RPM 实验，不能记为 TV 产品收益。内部 TV 源码、配置、设备记录和二进制不在本仓库发布。

## PM 接任记录（2026-12-09）

- **PM 交接：** 自 2026-12-09 起，LLVM/LLD 项目 PM 由 Claude Code 接任（前任为 ChatGPT 会话）。交接包固定的证据 HEAD 是 `ffcc8f1`。PM 已核实之后的三个增量提交：
  - `491a6a6`：GStreamer Outliner RPM A/B，见下文第 6 条；
  - `5df5a9a`：正式评审的 owner 操作步骤，见 [OWNER_STEPS](../experiments/formal_review_submission_2026_12_09/OWNER_STEPS.md)；
  - `01d47e5`：Chromium/CoreCLR 输入门禁，结论为 INPUTS PARTIAL，Guide 已移除 `size_oz`。
- **运行状态：** 接任时本机没有 GBS、ninja、clang、ld.lld 或 QEMU 任务在运行，因此没有需要接续的执行中任务。本机 I/O PSI `full avg60` 约为 43，LLVM 构建一律放在 NVMe scratch。
- **本轮已下发任务：** 见 [CODEX_TASKS_2026-12-10.md](CODEX_TASKS_2026-12-10.md)，共四项：
  - T1：EHABI 补丁的正式分支回归，以及 RELR+EHABI 合并树回归；
  - T2：修复后 Safe ICF 的代表组件重链；
  - T3：ThinLTO 运行库 helper 绑定的定量；
  - T4：ThinLTO 配置评审基线刷新。
- **PM 事实修订（只读核实，T3 将给出正式证据）：**
  - 原结论"173 个配对 ELF 中只有 HarfBuzz-subset 新增 `libgcc_s`"只统计了 `DT_NEEDED`。按导入统计，GStreamer ThinLTO 有 **111/157 个 ELF 新增 354 个 `__aeabi_*@GCC_3.5` 动态导入**，Dali3 为 5/10。
  - GStreamer ThinLTO 的 `.text` 合计 −110,612 B 全部集中在这 111 个 ELF（其余 46 个 ELF 为 +1,252 B），与 `libgcc.a` helper 的体积吻合。**在 T3 完成前，汇报中不得把 GStreamer ThinLTO 的 `.text` 下降写成 ThinLTO 优化收益。**
  - RPi4 6.12.80 内核 `Makefile:812-813` 中，`CONFIG_CC_OPTIMIZE_FOR_SIZE` 对应 `-Os`，不是 `-Oz`；`CONFIG_THUMB2_KERNEL` 可用（`CPU_V7=y`，`ARM_UNWIND` 已启用）。**按现行约束，Kernel Size 方案仍保持排除**；Thumb-2 内核是否立项由用户决定（见下表 U3）。
- **待用户决定或执行：**

| # | 事项 | PM 建议 |
|---|---|---|
| U1 | 在内网机器执行 Kernel DCE 的 `baseline` 和 `dce` 构建（[Guide](../build_guides/rpi4_kernel_dce_61280/README.md)） | 最高优先级，周五最缺的量化项 |
| U2 | ~~正式提交评审~~ **暂缓（用户 2026-12-10 决定：研究阶段不提交）** | 补丁和 `SUBMIT_MESSAGE.txt` 保留备用。需要镜像级数字时，用户可上传到 sandbox 做镜像编译 |
| U3 | 是否给内核增加一个 `thumb2` 单变量 Candidate（复用 DCE 的 Baseline，不涉及 `-Oz` 或 Size 选项） | 建议在 DCE 结果回传后再决定 |
| U4 | Chromium/CoreCLR 由 owner 补录与镜像匹配的最终链接 argv 和 rsp | 周五后执行；没有补录前不启动大型 Candidate |

## 项目阶段（用户 2026-12-10 决定）

当前是**研究阶段**：目标是找出所有对 Tizen 轻量化有效的方法，**暂不正式提交补丁**。验证方式以包级构建（GBS）或只重链为主；只有确实需要镜像级数字时，才请用户上传到 sandbox 做镜像编译。周五（2026-12-11）要拿出阶段性成果，因此不安排耗时长的镜像构建。

## 后续方向：运行时内存（用户 2026-12-10 要求记录）

目前的结果几乎都是静态体积。下一阶段要**优化运行时内存**，指标是 PSS、Private Dirty 和常驻代码页，静态字节只作参考。已有的真机数据如下：
- 12-03 Idle 快照：`system_runtime_memory_hotspots/g0/run_20261203_root`。稳定 51 进程 cohort 的 PSS 约 270 MB；Top 30 ELF 的 PSS 约 78 MB，其中 Private Dirty 约 16.8 MB。Chromium impl 一个库就有 21.8 MB PSS，其中 5.8 MB 是 Private Dirty。
- RELR 镜像真机 A/B：Idle cohort PSS −1.53%，但有混杂因素。
- geocoding 私有目录 Pilot：目标映射 PSS −2,976 KiB。

本周任务见 [CODEX_TASKS_2026-12-11_RUNTIME.md](CODEX_TASKS_2026-12-11_RUNTIME.md)：RT1 离线拆分，可以直接执行；RT2 真机验证要等用户授权，且只能用 `.26`。
- 2026-12-10 更新：板子暂不可用，用户不授权，RT2 暂停。改发全离线批次 [CODEX_TASKS_2026-12-11_R3.md](CODEX_TASKS_2026-12-11_R3.md)：RT1、O1（保持 `DT_NEEDED` 顺序的 helper 注入）、O2（EHABI 感知 ICF v2 原型）、O3（unwind 表普查）、O4（动态符号表中的静态库外泄普查）。

**仓库问题（待用户决定）：** 公开研究仓库中有 95 个文件包含局域网设备地址，违反"公开仓库不写设备地址"的约束。建议先在当前文件中把地址替换为占位符；要清理 git 历史则需要强制推送，必须由用户决定。

## PM 审核记录：R2 批次 D1–D7（2026-12-10）

Codex 推送到 `f2d34c8`。PM 已对照报告和原始数据复核：

| 任务 | Codex 判定 | PM 判定 | 依据 |
|---|---|---|---|
| D1 修复代价 | PARTIAL | **采信** | 同一批 169 个输入：修复保留了 GStreamer 98.1%、Dali3 60.5% 的 `.text` 收益；原版 LLD 有真实错误折叠的反例 |
| D2 输入级 EHABI 审计 | PASS | **采信** | 修复版 2,555/2,555 为 SAME；原版在 Dali3 中有 77 处 DIFFERENT；5/5 个正样本通过自测 |
| D3 libcall 原型 v2 | FAIL | **改判为研究结论** | Codex 说的"新增 `raise`"是相对 E 而言，原生构建本来就有这个导入；helper 导入集合 155/157 与原生一致。关键数字：ThinLTO 相对原生 `.text` **+30,548 B（+0.37%）**，PT_LOAD +17,164 B |
| D4 helper 普查 | PASS | **采信** | 2,837 个 ELF 哈希核验通过；静态上限 735,400 B，其中 32 位除法 409,816 B |
| D6 共享 helper | FAIL（ABI） | **改判 ABI 门槛为通过** | 唯一的非 helper 变化是 108 个 ELF 少了 `raise@GLIBC_2.4`（CSV 已核实，没有任何新增）。PM 用 `nm` 确认 GCC 14.2.0 `libgcc.a` 中只有 `_dvmd_lnx.o`（`__aeabi_idiv0`/`__aeabi_ldiv0`，除零时调用 `raise(SIGFPE)`）引用 `raise`；改为共享后由 `libgcc_s` 提供，除零行为不变。FAIL 是因为 PM 任务书中"非 helper 导入不变"这条门槛写得过严。结果：`.text` −137,584 B，PT_LOAD −121,828 B。RPM 阶段 BLOCKED_AUTH，需要用户在场完成认证 |
| D7 全镜像归因 | PASS | **采信** | 只读普查；`.dynsym` + `.dynstr` 为 64,137,961 B；exidx + extab 为 22.9 MB；TFLite、OpenBLAS、gRPC 存在重复嵌入 |
| D6b 共享 helper RPM A/B | PASS（研究） | **采信**（PM 用 CSV 重算 32 个 RPM、13 个运行时 RPM 和 157 个 ELF 的 `.text`/PT_LOAD/`.rel.plt` 合计，全部一致） | 运行时 RPM −17,556 B（−0.31%），ELF −121,816 B；编译参数 1304/1304 一致。新发现：`LDFLAGS` 被 Meson 放在库列表之前，导致 157/157 个 ELF 的 `DT_NEEDED` 顺序改变（`libgcc_s` 排到最前），依赖集合不变。后续可试把参数放到链接行末尾以保持原顺序 |

## PM 审核记录 R3（2026-12-11，全部离线）

| 任务 | Codex 结论 | PM 判断 | 复核与要点 |
|---|---|---|---|
| RT1 运行时内存拆分 | PARTIAL | **采信** | 51 进程 PSS 270,484 KiB：ELF 映射 48.5%（Private Dirty 44,276 KiB，16.4%），匿名内存 44.1%，设备/GPU 6.9%。前 20 个 Private Dirty 热点中只有 5 个与静态 ELF 哈希匹配，其余来源不明。Chromium impl 的 5,808 KiB 中有 5,048 KiB 落在重定位写入的 RELRO 区域。注意：Chromium 使用自带的 LLD，Tizen LLD 的改动作用不到它。RELR 真机 A/B 判为无法下结论 |
| O1 `DT_NEEDED` 顺序 | PASS | **采信**（CSV 复核：157/157 R0 一致，顺序、集合、`.text`、PT_LOAD、helper 数都一致） | 参数放在驱动程序的 `-lgcc` 之前（即链接行末尾）可保持原顺序。包级别或工具链级别的末尾注入方式还没有实现 |
| O2 EHABI ICF v2 | PASS（E4） | **采信**（CSV 复核 Dali3 98.953%、GStreamer 98.103%；PM 审阅补丁：比较 extab 字节和重定位的偏移、类型、目标符号、加数，不认识的编码不折叠，属于保守实现） | 77 对错误配对只对应少折叠 35 个节，二者不矛盾：一个折叠类按 extab 拆成两类时，被折掉的节只少一个。待补：完整 `check-lld`；负例 lit（extab 字节相同但 typeinfo 目标不同）；ARM 异常运行测试 |
| O3 unwind 普查 | PARTIAL（E1） | **采信**，有一处小的账目问题 | 分类表各行合计 22,886,488 B，比报告总数 22,856,722 B 多出 2 个调试副本的 29,766 B。关键事实：ARM `%__optflags` 含 `-fexceptions`，对 C 代码也生效。C 代码现实可去掉的主要是 extab（不超过 0.54 MB）；要去掉 exidx 必须关闭 unwind 表，会影响 backtrace |
| O4 导出外泄普查 | PARTIAL（E1） | **采信** | 3 个 gRPC 库外泄 5,937 个 absl 导出，约 1.43 MB；弱绑定 C++ 导出的代理值 20.7 MB，与前者重叠，不能相加 |

- 已更新 HQ 汇报（新增"运行时内存（下一阶段）"小节）和 `TECH_MATRIX_15.md` 第 5、16、18、19 行。

## PM 审核记录 R4 H1（2026-12-11）

**结论：PASS（E4），采信。** PM 已核对 `runtime-results.csv`、`fold-addresses.csv`、`negative-cases.csv` 和测试源码。
- 在 QEMU ARM 中复现了上游 LLD 22.1.8 的运行时缺陷：`catch_int` 与 `catch_long` 被合并到同一地址，`catch (long)` 接住了 `int` 异常（`CATCH=11,11`，退出码 89）。修复版和 v2 正确（`CATCH=11,22`）。v2 仍会合并异常处理完全相同的那一对函数。
- `check-lld`：v2 2,560 项 0 失败，未打 v2 的修复版 2,559 项 0 失败。
- 5 类负例在 v2 下都不折叠，原版 LLD 全部折叠。
- 公开检索未见上游有该问题的已知报告。是否向上游报告由用户在研究阶段结束后决定。

## PM 审核记录 R4 B 组（2026-12-11）

| 任务 | Codex 结论 | PM 判断 | 要点 |
|---|---|---|---|
| G1 C 代码 `-fno-exceptions` | 推广 FAIL；构建 PASS | **采信**（CSV 重算的 ELF、exidx、extab、`.text`、PT_LOAD、32 个和 13 个运行时 RPM 合计全部一致） | 体积 −206,180 B 来自 unwind 条目被删除（19,392 个 inline 条目只剩 156 个），QEMU 回溯从 7 帧变成 1 帧。结论：这部分字节就是栈回溯能力本身。是否需要设备端回溯，要由产品 owner 决定 |
| G2 libgcc shim | BLOCKED | **改判为假阴性，属于 PM 任务书的问题** | 预检把 `-L` 直接插在 LLD argv 中 GCC `-L` 之后；而实际经过 Clang 驱动程序时，用户 `-L` 会排在工具链 `-L` 之前（`Gnu.cpp` 第 438–440 行）。已发 G2r 重做预检 |
| G2r | BLOCKED | **采信诊断** | Clang 驱动确实把 shim 的 `-L` 放在 GCC `-L` 之前（第 12 项对第 13 项）。崩溃（139）的原因是递归：shim 里的 `-lgcc_s` 找到 `libgcc_s.so` 链接脚本 `GROUP(libgcc_s.so.1 -lgcc)`，其中的 `-lgcc` 又找回 shim。PM 批准 G2r2：shim 改为直接写 `libgcc_s.so.1` 的绝对路径 |
| G2r2 | BLOCKED（门槛的字面要求） | **改判为已证明 shim 生效** | libgstreamer：R0 与原产物一致；加 shim 后的结果 SHA `3eaaa625…` 与 O1 R1 逐字节一致，且与 R0 不同。LLD 的 `--trace` 本来就不列出链接脚本，所以"--trace 显示 shim"这个门槛是 PM 写错了。已发 G2r3，改用 SHA 作为判据 |
| G2r3 | PASS（E4） | **采信**（CSV 复核：157/157 个 ELF 的 `DT_NEEDED` 集合和顺序与 Baseline 一致，与 D6b 的 `.text`、PT_LOAD、helper 导入数一致；预检 5/5；13 个运行时 RPM −16,788 B） | 依赖顺序问题在包级别解决。shim 只是研究手段，产品化形态应是 Clang 驱动中的一个选项（`AddLibgcc`），可作为下一阶段的 LLVM 改动项 |

- 2026-12-10：真机仍未到位，下发全离线批次 [CODEX_TASKS_2026-12-10_R5.md](CODEX_TASKS_2026-12-10_R5.md)：C1（Clang 驱动选项原型）、M1（重定位脏页普查）、B1（`-Bsymbolic-functions` 重链）、A1（ARM/Thumb 模式与残留节普查）、D1（跨库重复代码的字节级证明）。任务书新增"门槛解释"规则，避免再因门槛字面要求出现假阴性。

## PM 审核记录 R5（2026-12-10）

| 任务 | Codex 结论 | PM 判断 | 要点 |
|---|---|---|---|
| C1 Clang 驱动选项 | PARTIAL | **采信** | 5/5 个目标的结果与 O1 R1 逐字节一致；Driver 测试的 36 项失败两侧相同，是环境问题，没有新增失败。PM 审阅补丁发现一处边界问题：判断"第一个 `-lgcc`"时检查的是整条 argv，用户自己在前面写了 `-lgcc` 时，这个选项会悄悄失效 |
| M1 重定位脏页 | PARTIAL | **采信**，是本批最重要的发现 | Chromium impl 加载时必然被写的页 1,452 页（5,808 KiB），与 G0 实测的 Private Dirty（5,808 KiB）完全相等。全镜像只由符号重定位造成的脏页仅 150 页 |
| B1 `-Bsymbolic-functions` | PARTIAL | **采信，暂停**；实验对象选错，责任在 PM | PM 核实：GStreamer 各子项目的 `meson.build` 本来就加了 `-Wl,-Bsymbolic-functions`，所以只有 CUDA 库有变化。若以后重启这个方向，应先普查哪些 ELF 没有开启这个选项 |
| A1 ARM 模式与残留节 | PARTIAL | **采信** | 没有可以直接做的杠杆；Thumb-2 需要先拿到 OpenBLAS 的构建参数 |
| D1 跨库重复代码 | PARTIAL | **采信** | 修正了汇报中的数字：TFLite 逐字节相同 438 KB（之前按同名符号估算 4.6 MB）；gRPC 仅 20 KB，不再作为方向 |

- 已更新 HQ 汇报、`TECH_MATRIX_15.md` 第 5、16、17 行，并新增第 20 行（重定位脏页）。

- 2026-12-10：用户授权用 RPi4 `<device>`（即 12-03 做 G0 快照的那台机器）做真机验证，替代原 RT2 指定的 `.26`。任务书为 [CODEX_TASKS_2026-12-10_RT2_DEVICE.md](CODEX_TASKS_2026-12-10_RT2_DEVICE.md)：RT2a 除法微基准、RT2b GStreamer 共享 helper 的进程级 A/B、RT2c 同一镜像的重定位脏页验证。授权只覆盖任务书列出的操作：只在私有目录中操作，不刷机，不改系统，结束后执行 `sdb root off`。

## PM 审核记录 RT2-D（2026-12-10，真机，E5）

PM 已核对 RT2A/B/C 报告、`rt2a-summary.json`、`rt2c-top30.csv`；新文件中没有设备地址泄漏；设备的私有目录已删除，UID 已恢复为 5001。

| 任务 | 结论 | PM 判断 |
|---|---|---|
| RT2a 除法微基准 | PASS | **采信**。共享 helper 每次除法的耗时与静态 helper 相比只差 0.4–0.7%。**硬件除法的 32 位除法耗时只有 helper 的约 10%**，这给"硬件除法"方向增加了很强的性能理由 |
| RT2b GStreamer 私有 A/B | PASS | **采信**。计算型管线的差异无法区分；短 WAV 管线慢约 1.2%（证据偏弱）。新发现的代价：GStreamer 库的 Private Dirty +12 KiB，因为新增的 GOT 项在 BIND_NOW 下每个进程都要写一次。代码段省下的页是多个进程共享的，所以只有加载 GStreamer 的进程很多时，这个代价才需要考虑 |
| RT2c 同镜像重定位脏页 | PASS | **采信，并修正 PM 之前的说法**。前 30 个库中有 27 个是小型基础库，每个只有 2–6 个页被重定位写到，但被 20–50 个进程分别加载，合计实测 13.9 MB，静态估算 14.4 MB。Codex 认为这不能证明因果，PM 同意；但逐库的量级吻合，足以支持"ELF 私有脏页主要是每个进程各自重定位的固定开销"这一判断。PM 之前在汇报中写的"主要矛盾在相对重定位"不准确，已改正：单独消除任何一类重定位都释放不了多少页。下一阶段的方向：减少每个库的可写页数，以及跨进程共享重定位后的页 |

- 已应用的更新：
  - `TECH_MATRIX_15.md`：第 2、3、5、7、13 行，以及新增的第 16–19 行（共享 helper、跨库重复代码、unwind 表、EHABI 精确 ICF）；
  - `DELIVERY_MATRIX.md`：EHABI、ThinLTO 两行，正式评审一栏改为"暂缓"；
  - `HQ_SUMMARY_ZH_EN.md`：按"方法全景"结构**重写为周五汇报稿**（中文和英文）。
- 待办：D6 的 GStreamer RPM A/B 需要用户在场认证 GBS。

## PM 审核记录：夜间批次 T1–T7（2026-12-10）

Codex 夜间批次已推送到 `4820047`。PM 对照本地原始数据逐项复核，结论如下：

| 任务 | Codex 状态 | PM 复核 | PM 结论 |
|---|---|---|---|
| T1 正式分支回归 | PASS | scratch 中 E/C 树相对 `d690b3a` 的改动与两份已保存补丁一致（`git apply -R --check`）；`ld.lld` SHA 一致；PM 本地重跑 E 树 lit 结果为 2,559 PASS / 624 UNSUPPORTED / 0 FAIL | **采信**。EHABI 补丁升级为"正式分支已验证"，可以和 RELR 一起提交评审（U2） |
| T2 修复后 Safe ICF | PARTIAL | `components.csv` 共 169 行，R0 全部 exact；各项求和与报告一致 | **采信组件数字**。修复前后**不是同一输入集合**，不能和旧镜像 −65,756 B 对比，修复的代价由 D1 补测 |
| T3 helper 归因 | PASS | 99 个原生 ELF 含 `_udivmoddi4` 精确副本，Candidate 中为 0；两次重链均 R0 exact | **采信** |
| T4 ThinLTO 配置基线 | PASS | master `998eedd`；两份 project_config 与上次评审时相同 | **采信** |
| T5 libcall 原型 | PARTIAL；推广 NO-GO | 逐 ELF 拆分：原型未改动 helper 绑定的 44 个 ELF，ThinLTO 相对原生 `.text` 为 −744 B；被改动的 113 个 ELF 为 −108,616 B，原型改回静态后为 +6,244 B，此时仍有 265 个传递 helper 是动态导入 | **新增结论：GStreamer ThinLTO 的 −107,556 B 基本全部来自 helper 迁移，ThinLTO 本身的代码体积效果约为 0 到略增。** 已更正汇报稿和各矩阵。原型 v2 由 D3 跟进 |
| T6 镜像 helper 普查 | BLOCKED | 属于 PM 任务书的前提错误：本地从未解包 rootfs | 在 D4 中授权，在 NVMe 上隔离解包本地已有的压缩包 |
| T7 汇总 | PASS | 建议的修改都只写在 SUMMARY 里，没有直接修改矩阵 | PM 已按审核结果改写并应用，比 Codex 的建议多了 ThinLTO 归因更正 |

- 已经应用的修改：`TECH_MATRIX_15.md` 第 2、3、7 行；`DELIVERY_MATRIX.md` 中 Safe ICF policy、ThinLTO Base、ThinLTO package 三行；`HQ_SUMMARY_ZH_EN.md` 的中英文段落；以及所有引用 −107,556 B 的交付文档（都加了归因链接）。原始实验报告和台账的数据保持不变，`thinlto_gstreamer_product/REPORT.md` 只在开头加了一条更正说明。
- 下一批任务见 [CODEX_TASKS_2026-12-10_R2.md](CODEX_TASKS_2026-12-10_R2.md)：D1 测量修复代价并给出真实组件中的错误折叠反例，D2 做覆盖全部折叠的输入级 EHABI 审计，D3 做 libcall 原型 v2，D4 做镜像 helper 普查。

## 固定研发约束

- **`-Oz` 排除：**取消 Dali3 `-Oz` ABI 深挖、GStreamer `-Oz` 构建、Kernel Size 中任何可能使用 `-Oz` 的方案及后续应用研究。已完成的 Dali3 `-Oz` 产物仅作历史数据保留，不列入总部重点成果或下一步任务。Kernel 活跃构建脚本只接受 `baseline|dce`。
- **MLGO、Orderfile 排除：**两者属于其他独立任务，本工作不安排研究、实验或汇报成果。
- **代表性约束：**LWE、Bluetooth、EFL 不作为主要 TV 代表组件；使用 RPi4 Dali3、GStreamer、Chromium、CoreCLR 与当前 RPi4 Kernel 的实际证据，不能把 RPi4 收益写成 TV 收益。
- **复用与安全：**ThinLTO 平台适配必须完成，但不重建已有 Dali3/GStreamer A/B；RELR/Safe ICF 不重复普通单包验证；未通过 ABI、EHABI、功能、安全和实际运行门禁前不全局启用。大型 Kernel 构建在资源充足的内网机器独立执行；当前不连接设备、不刷机、不擅自启动 QuickBuild 或提交 Gerrit。

## 已完成且保留的成果

| 方向 | 已验证事实 | 适用范围与交付状态 | 证据 |
|---|---|---|---|
| Guarded RELR | RPi4 实验镜像新增 1,329 个 RELR ELF；配对 ELF 合计 −6,783,840 B、动态重定位表 −6,918,456 B。镜像下载包 +117,941 B，存在 Base 输入漂移，不可归因为严格单变量镜像收益。 | 旧实验镜像与局部真机数据有效；正式 `tizen_base` 移植的本地 LLD 回归 2,557 项通过，尚未正式合入。 | [阶段报告](../experiments/tv_optimization_delivery_2026_12_09/REPORT.md)、[交付矩阵](../experiments/comprehensive_delivery_batch_01/DELIVERY_MATRIX.md) |
| Safe ICF | 旧 RPi4 镜像 `.text` 合计 −2,613,884 B；下载包 +459,867 B。 | 旧收益先于 ARM EHABI 正确性修复；修复版镜像收益仍 UNKNOWN。独立正确性补丁本地 check-lld 2,559 项通过，尚未正式合入。 | [阶段报告](../experiments/tv_optimization_delivery_2026_12_09/REPORT.md)、[交付矩阵](../experiments/comprehensive_delivery_batch_01/DELIVERY_MATRIX.md) |
| ThinLTO | GStreamer 1.24.11 的官方快照 GBS A/B 匹配 409/409 依赖；157 ELF −107,556 B（[2026-12-10 归因更正：主要是 libgcc helper 改为动态导入，非 ThinLTO 优化](../experiments/lld_libcall_static_binding_prototype_2026_12_10/REPORT.md)），主 RPM +3,304 B。Dali3 新单变量 GBS A/B 匹配 459/459 依赖，454 个 bitcode 编译及 LLD backend 确认；核心 ELF −170,408 B，主 RPM +31,088 B，326 个弱导出消失。 | 平台默认关闭适配必须继续；Dali3 严格 ABI 未通过，不直接启用。 | [GStreamer A/B](../experiments/thinlto_gstreamer_product/REPORT.md)、[Dali3 ThinLTO](../experiments/dali3_multiopt_2026_12_09/THINLTO_RPM_REPORT.md) |
| 其他技术 | Dali3 Machine Outliner：核心 ELF −25,248 B、主 RPM +16,820 B，静态动态 ABI 相同但 EHABI 语义未验证。新 Dali3 GFM 真实对象 `.text` +7,952 B，分配节合计 +10,760 B；WPD 样本缺所需类型元数据。 | 均为 RPi4 包/对象静态结果；GFM 直接包级扩大停止，WPD 包级 NOT_TESTED。`-Oz` 只保留历史证据。 | [Outliner](../experiments/dali3_multiopt_2026_12_09/OUTLINER_RPM_REPORT.md)、[本轮报告](../experiments/friday_delivery_2026_12_09/REPORT.md) |

## 最新决策和当前任务

1. 以 RPi4 Baseline QuickBuild 1247737、Unified `20261203.094314`、Base `20261203.022926` 为当前匹配输入。代表组件优先为 Dali3 adaptor、GStreamer、Chromium、CoreCLR 和 RPi4 Kernel 6.12.80；TV 使用相应组件家族但版本可能不同。LWE、Bluetooth、EFL 不作为主要产品代表。
2. Dali3 官方 SRPM/spec 已校验；**GBS Baseline 与 C++ `-Oz`、ThinLTO、Machine Outliner 三个独立 Candidate 均构建成功**。459 个依赖 NEVRA、Clang/LLD 二进制哈希和 454/454 配对编译 argv 已固定；除各自受控变量外，原有 function/data sections、GC、`--as-needed` 和局部 visibility 均保持。`-Os` 仅在 Oz Candidate 的 C++ 编译中改为 `-Oz`。基线主 RPM 911,608 B、核心 ELF 2,205,408 B；详见 [Baseline](../experiments/dali3_multiopt_2026_12_09/REPORT.md) 和三个独立结果。Visibility 已有 454/454 项目编译启用 `-fvisibility=hidden`，不重复构建。原始 RPM、构建根、完整日志和进程 argv 留在当前 workspace，公开仓库只保存脱敏汇总及哈希。
3. RPi4 Kernel 源码、spec、`.config`、`zImage` 和 `Module.symvers` 已由匹配快照 SRPM/RPM 固定。该 ARM32 源码未选择 Clang LTO 所需的 Kconfig 架构能力，Kernel ThinLTO 为 BLOCKED。DCE 原 spec/差分与固定 SHA 匹配，活跃[高容量机器构建入口](../experiments/rpi4_kernel_dce_size/build_on_machine.sh)只允许 `baseline|dce`；[本地预检](../experiments/rpi4_kernel_dce_size/DCE_PREFLIGHT.md)通过，实际构建、linker script/KMI/启动门禁仍 NOT_TESTED。
4. GStreamer 不重复 ThinLTO A/B。一次使用真实 Core 链接输入的 `--exclude-libs=ALL` 单变量重链已完成：Baseline replay 与原 ELF SHA 完全一致，Candidate 也字节一致，体积/动态符号收益为 0，故该 Core 链接不推广此选项。RPM 和运行时未测。见[重链报告](../experiments/gstreamer_visibility_relink/REPORT.md)。
5. GStreamer Core 真实 Thumb-2 对象硬件除法重放：代码节 −118 B、32 位 helper 重定位 39→0；使用原始最终链接 argv 的[独立 Core DSO 重链](../experiments/gstreamer_hwdiv_component/REPORT.md)进一步得到未剥离 ELF −1,640 B、`.text` −744 B，PT_LOAD 虚拟字节总量不变，RELRO 虚拟范围 +736 B。静态 ABI/权限门禁通过，RPM、运行性能及 EHABI 语义未测。已保存一台 RPi4 的四核 `idiva/idivt` 证据，但**不能推定全产品 CPU/ISA 覆盖**，softfp 原 ABI 保持。Machine Outliner 的包级 EHABI/性能门禁仍未关闭；GFM 当前真实对象增长，不做全包扩大。
6. GStreamer 1.24.11 Machine Outliner 独立 GBS RPM A/B 已完成：409/409 依赖相同，1,304/1,304 编译 argv 仅增加 `-moutline`，157 个配对 ELF 合计 −287,216 B（−2.071%）、`.text` −296,900 B，但主 RPM +18,020 B（+2.243%）、13 个运行 RPM +125,692 B（+2.198%）、EHABI exidx +9,576 B。静态 ABI/安全及隔离 QEMU 基础功能通过，EHABI 语义和真机性能未知。**尺寸目标下包级推广 NO-GO**；见[实际报告](../experiments/gstreamer_outliner_rpm/REPORT.md)。
7. RELR 正式分支评审与 Safe ICF EHABI 正确性评审独立推进，[审阅交接](../experiments/friday_delivery_2026_12_09/FORMAL_REVIEW_HANDOFF.md)保留原有补丁和回归身份；未获评审/产品授权前不全局启用。

## 阻塞与准入

- 当前工作机 30 GiB RAM，2026-12-09 构建前约 18 GiB available，4 GiB swap 基本占满；GBS 设 `--threads=1`、Dali spec `jobs=2`。大型 Kernel、Chromium、CoreCLR 构建转交有资源预算的内网机器；不要求当前主机 SSH 控制。
- Dali3 的正常图形认证已由用户完成，单个私有 user/mount namespace 中的顺序构建全部成功并退出；[脱敏准入记录](../experiments/dali3_multiopt_2026_12_09/BUILD_ADMISSION.md)不包含凭据。后续没有待运行的 Dali3 Candidate 构建。
- 高性能机器仍需实际工作路径、可访问的已匹配 Base/Unified 仓库、Clang/LLD 二进制哈希及构建资源限额。可执行的 RPi4 Guide 在 [构建目录](../build_guides/tv_optimization/README.md)；合成脚本自测不算实际构建。
- Dali/Kernel 的 ABI、EHABI、功能、安全、模块及运行时门禁分别执行。没有真机数据的静态体积变化不得写成 PSS 或性能收益。本轮不连接设备、不刷机、不启动 QuickBuild。

## 下一步与证据索引

1. ThinLTO 配置 owner 评审默认关闭补丁和包级 opt-out；Dali3 owner 审核 326 个弱导出及插件/SDK 消费者，GStreamer owner 审核 `libgstcuda`，运行库 owner 审核 HarfBuzz `libgcc_s`/`GCC_3.5`；公开归档保持 native 直至合同验证。
2. Kernel DCE 仅由具备资源的内网机器按[精确 SRPM/GBS 执行 Guide](../build_guides/rpi4_kernel_dce_61280/README.md)独立构建；当前体积、模块/KMI/启动结果仍 NOT_TESTED。内网已有 `kernel-rpi` checkout 可用于源身份核对，但需以固定 SRPM 运行现有脚本，不得静默替换源码。ARM32 Kernel ThinLTO 继续保持 Kconfig BLOCKED。
3. Machine Outliner 只考虑有实际业务收益的定向使用；GFM 当前对象成本增加，WPD 缺 backend 证据。硬件除法仅限已核实 `idivt` 的目标，Compiler-RT/Libunwind 保持 ABI/异常门禁。
4. 总部汇报使用 [当前阶段报告](../experiments/tv_optimization_delivery_2026_12_09/REPORT.md)、[技术矩阵](../experiments/tv_optimization_delivery_2026_12_09/TECH_MATRIX_15.md)和[输入状态](../experiments/tv_optimization_delivery_2026_12_09/TV_INPUT_STATUS.md)，逐项注明 RPi4 实测、历史机制验证、源码支持或 NOT_TESTED/BLOCKED。

- 2026-12-11：周报已整理到 Claude Docs（私有）。真机已释放给用户的其他任务；在 R6 产出需要上机验证的候选之前不申请设备。下发长任务 [CODEX_TASKS_2026-12-11_R6.md](CODEX_TASKS_2026-12-11_R6.md)：L1 ICF EHABI 缺陷在 LLVM 主线上复核，并准备上游复现材料（不提交）；L2 私有脏页按可写区域归属；L3 可写页布局重链原型；L4 共享 helper 推广的收益与代价表；L5 Clang 驱动选项的边界修复。

## PM 审核记录 R6（2026-12-11）

| 任务 | 结论 | PM 判断 |
|---|---|---|
| L1 主线复核 | PASS（E4） | **采信，是重要成果**。LLVM 公开主线（`3acf22533a7a`，2026-12-10）上，原版 LLD 仍输出错误的 `CATCH=11,11`，5 类负例全部被合并。两套补丁移植到主线后，`check-lld` 都是 2,648 项通过、0 失败，异常处理结果都正确。在 GitHub issue/PR 中做了有限检索，没有发现相同的问题报告。上游问题说明草稿和合成复现材料已就绪，**未提交**；是否以及何时向上游报告，由用户在研究阶段结束后决定 |
| L2 可写页归因 | PASS | **采信**。按 VMA 拆分：RELRO 11,984 KiB、RW 数据 5,524 KiB、BSS 1,080 KiB。按进程来源拆分：由 systemd 启动的服务 15,004 KiB，全部私有；launchpad fork 出来的进程 2,964 KiB 私有，另有 1,688 KiB 已经共享。布局优化的上限只有 29 个虚拟页。结论：运行时内存的主要手段是服务的启动方式（从预先初始化的进程 fork，使重定位后的页可以共享），不是 LLD 的布局。这需要交给系统 owner 评估 |
| L3 布局重链 | PASS（静态） | **采信，不推广**：可写页减少 7 页，但 ELF 增大 29,912 B |
| L4 helper 推广收益与代价 | PARTIAL | **采信为上限模型**：Idle 时只有 136/594 个 ELF 被加载；GOT 的运行时代价很小 |
| L5 驱动选项边界修复 | PARTIAL | **采信** |

- 执行事件：Codex 在一次文件名枚举时误触 Orderfile 目录，收到权限拒绝；没有打开其中的文件，也没有修改目录或锁，之后已限定检索范围。PM 已记录在案，后续任务书继续明确禁止访问。

- 2026-12-11 gRPC 预检（`cb408d6`）：采信。gRPC 的 23 个 ELF 中，`.dynsym` + `.dynstr` + `.gnu.hash` 约 9.40 MB，含 22,199 个 `grpc_core::` 内部导出；abseil 由动态库提供（`gRPC_ABSL_PROVIDER=package`）。Codex 判定 BLOCKED 的两条原因由 PM 作出决定：同 NEVR 的公开 SRPM 可以作为 A/B 的源码输入；必须保留的符号按"公开命名空间 + 实际使用"定义，并加做 helloworld 实测。决定已写入任务书"PM 决定"一节（`2220aaa`）。

### Kernel LLD 专项并入周报（2026-12-11）

- 来源：`lhmax2010/LLD-Image-Verify` 的 `kernel-result/`，固定提交 `9ba50d3c`。已读 FINAL_KERNEL_LLD_SUMMARY、SIDE_EFFECT_ROOT_CAUSE_SUMMARY，以及含 28 项的 OPTIMIZATION_DECISION_MATRIX。
- 周报中新增两项（总数 24 → 26）：
  - "Kernel 适配 LLD"：真机验证，E4 + E5（只到启动）。kdbus.o −20.22%，.debug_str −84.08%，kdbus.ko −0.79%；代价是链接 5.647 → 11.878 ms，峰值 RSS 7,700 → 53,348 KiB。
  - "LLD 链接开销优化"：已排除。5 类原型都有得有失，保持默认配置。
- 待办：Kernel owner 审批；Phase 16B 设备上的 kdbus 功能测试已暂缓，至今执行了 0 项。
- 不再给 Codex 派 Kernel LLD 任务。LLVM 自身的 PGO/ThinLTO/BOLT 另立方向。

## 状态快照与待办（2026-12-11，供会话中断后恢复）

**进行中**
- gRPC 动态符号表 A/B：已按 D-10（`cd0c637`）把 prompt 交给 Codex。镜像里的 23 个 gRPC ELF 与 RBS `tizen-unified-toolchain_20261209.132643` 中的 libgrpc 1.76.0-0 armv7l 按 SHA 一致，链接器标记为 `Linker: LLD 22.1.8`（来自 LLD_Image_Check 的 TARGET-LINKER-EVIDENCE.tsv）。构建改用 Toolchain 项目快照对；需要用户输入一次 sudo 密码。白名单 5,808 项，静态估算 −929,340 B。收到回报后，按 GBS_AB.md 审核。
- Codex token 控制：本仓库 `pm/CODEX_TOKEN_RULES.md`（`b36fd3b`）；Orderfile 用 `Orderfile/CODEX_TOKEN_RULES_CN.md` v2。之后每份 prompt 都要引用。

**已完成的节点（本周）**
- Kernel LLD 专项结项（LLD-Image-Verify `9ba50d3c`），已并入周报；周报方案数 24 → 26。
- 周报（Claude Doc）：https://claude.ai/artifact/LLHf93SFWJgoJXoEhVxuxo
- 给领导的一页 PPT：https://claude.ai/artifact/TUFY3cDMZUATv6vEpSBQTZ ，含 5 张数据卡、普查柱状图和下一步方向。

**未来计划（用户已确认"先记下，暂不做"）**
- **Chromium/WebEngine 内存**（2026-12-11 讨论）。结论：值得研究，但不做"整体替换成我们的工具链"。Chromium 自带的 LLD 是 22.0.0，与我们的 22.1.8 同代；它跟随上游 Clang 主干，依赖自带的 libc++ 和插件，并开了 -Werror，替换代价高。链接器方向的上限也有限：libchromium-impl 的重定位脏页为 1,452 页 = 5,808 KiB/进程（RPi4 Idle 时只有 1 个进程），RELR 不能减少这些脏页；大头内存在 V8、Blink 等的堆上。正确的问法是"由编译和链接决定的内存有多大、哪些选项能降"。分三步，每步都可以单独停：
  1. 离线摸底（E1）：取出 chromium-efl 的 GN args（ICF、RELR、LTO、相对 vtable、unwind、symbol_level）；按 vtable、类型信息、函数指针、字符串指针分类统计 libchromium-impl 的脏页来源。
  2. 只重链实验（E2）：用原始链接输入，换我们的 LLD 加 RELR/ICF 重链，量化文件大小和脏页的静态变化；不重新编译，因此避开 Clang 版本问题。
  3. 真机测量（需要设备，最好是 TV 或能跑多进程 WebEngine 的环境）：进程数、各进程 PSS 和 Private Dirty 的构成、是否从 zygote fork。
  - 主要杠杆：相对 vtable（`-fexperimental-relative-c++-abi-vtables`，Chromium 在 Android 上已使用，不需要换工具链）；zygote 预初始化；RELR/ICF 等链接选项。结论交给 Chromium/WebEngine owner。
- 其他待办（仍然有效）：ICF v2 组件包构建和真机异常路径测试；共享 helper 第二个组件，以及完整工具链回归；Kernel DCE 在内网构建；上游 ICF 报告的时机由用户在研究阶段结束后决定；"全局 LLD 覆盖"（排查其他 RPM 绕过 LLD、走 BFD 的中间链接）作为候选方向。
- 等待 owner 的事项：产品是否需要设备端回溯、CPU 是否支持 idivt、TFLite 内嵌版本、Chromium 能否减少重定位、系统服务的启动模型、Kernel owner 审批 kdbus 改用 LLD。
- 2026-12-11：领导汇报用的总结 md 放在仓库根目录 `LLVM_LLD_RESEARCH_SUMMARY_2026-12-11.md`，按体积、内存、性能、构建速度四类分开写，并列出后续研究。用户要求：一页 PPT 的形式不再使用；只写有效果的研究。
- 2026-12-11 gRPC D-10 审核（`fcec693`）：
  - Baseline 与镜像中的 23 个 ELF 逐字节一致；工具链为 Clang/LLD 22.1.8，GNU ld 调用为 0。
  - Candidate 链接 grpc_cpp_plugin 失败，原因是 PM 在 D-2 定的白名单漏了包内构建期使用者和非镜像库（libgrpc_plugin_support）。这是 PM 的规格错误。
  - 已下发 D-11：机械补充白名单 → 离线预检 → Candidate 只重建 1 次。
  - 教训：以后用全局 LDFLAGS 加 version script 时，白名单必须先覆盖该包全部链接产物的导入，并在构建前做静态预检。
- 2026-12-11 周报（Claude Doc LLHf93SFWJgoJXoEhVxuxo，rev 30）改版：
  - 标题之后新增"有效优化方案总览"：7 项有效方案的汇总表，以及两张新图（整镜像 RELR −6.78 MB / Safe ICF −5.57 MB；组件级体积减少 0.79%–4.2%）。
  - "本周进展摘要"改名为"本周工作进展"，并新增 unwind 包级验证、gRPC 符号表包级验证（Baseline 与镜像逐字节一致）、Chromium/WebEngine 方向评估。
- 2026-12-11 英文版周报（Claude Doc）：https://claude.ai/artifact/JP8M322TGaNHKN7ZT1g5NK 。结构与中文周报 rev 30 一致，10 张图全部重画为英文，明细表带 Stage 下拉。另有英文 HTML 页 https://claude.ai/artifact/LuiRmCxBf9kXb2SMYaYsNt ，以及 md/HTML 文件 weekly/WEEKLY_REPORT_2026-12-11_{CN,EN}.md 和 _EN.html。
- 2026-12-11 gRPC D-11 审核（`b3c9911`）：
  - 构建 PASS；23 个 ELF −10,458,796 B（−43.2%），已复算；运行时 RPM −1,858,424 B（−36.0%）。
  - 严格 ABI 门槛 FAIL：authorization_provider 少了 3 个 DT_NEEDED（upb_reflection、upb_textformat、libz），RPM Requires 少了 GLIBCXX_3.4.26，均属依赖减少。
  - Candidate 多出 5 条指标重复注册诊断，是真实的行为变化。原因是 PM 在 D-2 允许隐藏包内多处定义的符号，这是 PM 的规格错误。
  - QEMU 5.2.0 两边都在 strexd 上 SIGILL，属于环境问题。
  - 已下发 D-12：保留多处定义的符号；静态估算计入 .dynstr；改用较新的 qemu-user，先证明 Baseline 能通过；ABI 按严格口径和依赖减少分析两种口径报告。
  - 在 D-12 回环 PASS 之前，体积数字不进周报。
- 2026-12-11 按用户要求，在周报（中文 doc rev 32、英文 doc、md 和 HTML）中新增"优化方案说明"：7 个有效方案逐一写明问题、改动（补丁或选项）和位置，并给 ICF 小节补充了"要解决的问题"。以后的报告都按"问题 → 改动 → 代价 → 效果"的顺序写。
- 2026-12-12 给所长的汇报 md 已生成，放在本地 `LLD_Optimization/reports/02_lld_optimization.md`（未推送）。内容：LLD 覆盖率（IMG-1123 中 Unified 97.5%、整镜像 63.4%；IMG-1209 中 Base 72.8%、headed armv7l 82.4%）、58 个 Unified 包加 7 个 Base 包的适配修改、优化/排除/方向表（含 Orderfile）、ICF 缺陷、3 张图的数据、风险。规则：只用已验证数据并标注来源，没有数据写"未测"。

### gRPC D-12 审核与 D-13 决策（2026-12-16）

- D-12（`f991886`、`7e8d8d6`）：预检 83/83 PASS；Candidate 在 CMake 编译器测试链接阶段 FAIL（使用了 `--noinit` 复用旧构建根，map 未进入任何链接）；QEMU 8.2.2 私有二进制上 Baseline 回环 PASS、0 条诊断。
- 重复注册根因：`ResourceQuotaDomain` 的 5 个指标对象和 guard 在 `libgrpc++`/`libgrpc` 中被本地化。
- PM 规格错误：D-12 "多处定义一律保留"过宽，隐藏条目 46,204 → 7,696。D-13 改为只保留多处定义的或与包外同名的**非函数**符号；构建失败判为环境问题，不计入尝试次数。
- D-13 见 `pm/CODEX_TASKS_2026-12-11_GRPC_PREFLIGHT.md`（`b6fb539`）。下一项：D-13 结果出来后，在同一 Codex 会话中做共享 helper 的 Clang 选项完整回归。

### gRPC D-13 审核与 D-13a（2026-12-16）

- D-13（`8ed64fe`、`baf87df`）：预检 84/84 PASS；新增 4,195 个名字，隐藏 36,716 项，静态估算 6.72 MB；构建因 PM prompt 中"不下载"措辞而 BLOCKED，唯一一次构建机会仍在。
- PM 核实：D-11 的两个 RBS 冻结快照已从 download.tizen.org 下架（404）。**RBS 快照会滚动删除，今后的实验输入必须本地保全。**
- D-13a（`26a3a45`）：用 159 个 SHA 一致的缓存 RPM 建本地仓库，再构建 1 次；构建后核对包清单、工具哈希和 argv 一致性。

### gRPC D-13a 审核：方案判为有效（2026-12-17）

- D-13a（`2badfa9`、`ce9456c`、`74cef5e`）：本地仓库 159/159 一致；构建 PASS；三项一致性门槛 PASS。23 个 ELF −8,666,152 B（−35.8%），运行时 RPM −1,585,476 B（−30.7%），`.dynstr` −5,987,905 B。QEMU 8.2.2 回环 PASS，重复注册 0 条。强未定义符号 100% 能解析（唯一镜像使用者是 `aurum-bootstrap`）。PM 已用 CSV 复算。
- 严格 ABI FAIL，原因只有依赖减少（去掉 libz 和 `GLIBCXX_3.4.26`）。PM 接受，前提是 version 需求只有删除，由 L6 第 0 步核实。
- 剩余风险：11,911 个被隐藏的多处定义函数；去掉 zlib 依赖只有静态证据；无真机。
- 可以进入周报，标注"主机构建 + QEMU 回环，未上真机"。
- 下一项：`pm/CODEX_TASKS_2026-12-17_SHARED_HELPER_L6.md`（gRPC 收尾 + 共享 helper Clang 选项完整回归）。

### L6 审核：共享 helper Clang 选项研究阶段完成；下发 G-2（2026-12-17）

- L6（`fa3424b`、`074cc0d`、`44f9496`、`632e5cf`）：gRPC version 需求只删 4 项、没有新增，gRPC 依赖减少被接受。
- 共享 helper Clang 选项：Driver 套件新增失败为 0（剩下 7 个失败都是缺 `llvm-dis`/`llvm-objcopy`）；边界矩阵 112/112 PASS，L6 修复了 `-Wl,-Bstatic` 下的问题；回放 180/181，剩下 1 条是原始响应文件已删除（INCONCLUSIVE）。`patches/08c` 替代 08b。**研究阶段完成。**
- 下一项：`pm/CODEX_TASKS_2026-12-17_DYNSYM_G2.md`，把 gRPC 动态符号裁剪推广到第二个包。本轮只读：按包汇总、可行性门槛、试点包白名单预检。候选包括 libfst（vc-engine 应用私有库）、OpenUSD、nnfw、nntrainer、TFLite；V8 排除。

### G-2 审核与 G-3 决策（2026-12-17）

- G-2（`cfedcae`、`837c05c`、`53f648f`）：按包统计的代理值前 10 名是 OpenUSD 5.89 MB、vc-engine 3.65 MB、nnfw 2.26 MB、stt-engine 2.21 MB、WebAPI 1.57 MB、nntrainer、两个 TFLite 包、ICU、Dali3 UI。0/10 通过准入。试点 `inference-engine-tflite`：单一 DSO，代理值 941 KB，保留 1,857 个名字，隐藏 7,338 个条目。
- **PM 决定改变 Baseline 规则：** A/B 改为对齐"同一个现存快照已发布的 RPM"，不再要求与镜像一致。镜像对应的快照已滚动下架，无法复现；门槛本身不放宽。新快照的输入下载后立即冻结到本地仓库。
- G-3 见 `pm/CODEX_TASKS_2026-12-17_DYNSYM_G3.md`：用源码确认 `dlsym` 闭包 → 冻结 `tizen-unified-toolchain_20261214.135307` 的输入 → Baseline 构建（必须与已发布 RPM 一致）→ Candidate 构建 → 体积、ABI、符号解析、QEMU（`dlopen` 入口、与 NNStreamer TFLite 共存加载）。
- OpenUSD（公开 SDK，19 个导入者）留到以后；vc-engine 和 stt-engine 可能是预编译库，排除。

### G-3 审核：第二个包的体积结果有效；下发 G-3b（2026-12-17）

- G-3（`79b4ffb` 到 `15ff9bc`）：`inference-engine-tflite` 的 Baseline 与快照 `20261214.135307` 已发布的 RPM 逐字节一致。Candidate 只差 map 参数。ELF −1,185,404 B（−14.38%），RPM −190,496 B（−8.37%），`.dynstr` −794,347 B。严格 ABI PASS，没有依赖变化。QEMU 中入口调用和两种共存加载顺序 PASS。
- 推理两边都 FAIL：后端在偏移 0–3 检查 `TFL3`，而 FlatBuffer 的文件标识在偏移 4–7。这是组件已发布版本本身的缺陷，**由用户转给组件 owner**。
- G-3b：两边都加同一个只用于测试的修复，重建 B'/C'，比较推理输出（三种加载场景）。

### G-3b 审核：TFLite 后端判为有效；下发 G-4 nnfw 后端（2026-12-17）

- G-3b（`389386d`、`724912b`、`7391ed3`）：两边都加同一个只用于测试的 `TFL3` 偏移修复（补丁 SHA `622d2374…068b`），B' 和 C' 之间只差 map。三种加载场景 × 两边 × 两次，共 12 次运行，输出张量全部一致，SHA `0912d02c…e412`（20,656 B）。**动态符号裁剪在 `inference-engine-tflite` 上判为有效**（主机构建 + QEMU）。
- 组件缺陷：`src/inference_engine_tflite.cpp:139` 在偏移 0–3 检查 `TFL3`，依据 `flatbuffers/buffer.h:160–164`，文件标识应在偏移 4–7。**由用户转给组件 owner。**
- G-4 见 `pm/CODEX_TASKS_2026-12-17_DYNSYM_G4.md`：nnfw 的 3 个后端插件（cpu、ruy、train），核心库和 SDK 库不动；验证用 nnfw API 在 QEMU 中跑推理。

### 2026-12-17 G-4 audit (nnfw backends)

G-4 accepted for size/ABI/load: three dlopen'd backends ELF −1,504,728 B (−40.18%),
runtime RPM −107,232 B (−7.95%), Baseline 7/7 identical to published RPM, argv
single-variable, strict ABI PASS. Inference used zero input (bias-only output) →
issued G-4b (fixed-seed input + train factory dlopen RTLD_NOW probe, no rebuild).
Train step blocked by component (`TrainInfoLoader.cc:73–75`, unsupported loss in
the only example) — owner item, not ours. Dynsym now holds on 3 packages
(gRPC, TFLite backend, nnfw backends) pending G-4b.

### 2026-12-17 G-4b accepted; G-5 webapi-plugins preflight

G-4b (`ae5a6d1`) PASS, verified against `g4b-trials.csv`/`g4b-summary.json`: seed
20261217 input SHA `db042aa1…`, CPU and ruy 4/4 each byte-identical across arms and
repeats (output `185172dc…`, differs from zero-input `fa72f470…`); train factory
dlopen RTLD_NOW 4/4, 44/44 train→CPU bindings. Candidate ELF SHAs differ from
Baseline (right RPMs). nnfw backends dynsym = valid (host + QEMU). Training step
still blocked by component (owner item).
Dynsym method now holds on 3 packages: gRPC (23 ELF −8.67 MB, −35.8%), TFLite
backend (−1.19 MB, −14.4%), nnfw backends (−1.50 MB, −40.2%).
Next: G-5 read-only preflight of webapi-plugins (plugin-style, proxy 1.57 MB),
leaf plugins only; common libraries untouched.

### 2026-12-17 G-5 accepted; G-6 webapi-plugins A/B issued

G-5 (`fb33d77`) read-only preflight accepted: only `XW_Initialize` is looked up
(Chromium, LWE, WRT Node, desc_gentool); 40 leaf plugins eligible, 5 DSOs protected
(2 DT_NEEDED providers + 3 Chromium RTLD_GLOBAL preloads); proxy 1,188,737 B;
spec-only post-GYP Ninja edit; 637/637 deps from Unified 20261214.135307 / Base
20261214.053108. G-6 = Baseline (must match published RPM) + Candidate on the 40
leaves; functional gates: desc_gentool output identical in-build and under QEMU,
RTLD_NOW dlopen of all 40 after the 3 global preloads.

### 2026-12-17 G-6 accepted (webapi-plugins); G-7 plugin inventory issued

G-6 accepted: 40 leaves, 45 ELF −1,538,900 B (−10.72%), RPM −222,620 B (−8.93%),
Baseline 45/45 identical to published, strict ABI PASS, desc_gentool identical.
Bluetooth RTLD_NOW fail on both arms is a pre-existing component defect (picojson
`is<long>/get<long>` never defined; lazy JUMP_SLOT) → owner item.
Dynsym valid on 4 packages. G-7 = read-only image-wide inventory of dlopen-only plugin
DSOs to choose the next batch (remaining G-2 top-10 are SDK/prebuilt).

### 2026-12-17 G-7 accepted as ranking; G-8 preflight of 3 packages

G-7 (`c5b4c84`): strict admission 0/0 because Tizen-LLD provenance can't be proven
read-only (PM spec flaw) → provenance moves to each Baseline gate as in G-6.
≥50 KB candidates: 6 packages, proxy 1,742,071 B (nnstreamer 1,009,539; openusd SDK
deferred; eventsystem 194,500; singleo skipped, loader unknown; dali3-extension 99,210).
G-8 = read-only preflight of nnstreamer, eventsystem, dali3-extension Web Engine plugin.
Plan: dynsym potential is now small; close the rollout after G-8/G-9 builds and write
the method summary (whitelist rules D-2/D-11/D-13, Baseline==published rule, gates).

### 2026-12-18 G-8 accepted; G-9 nnstreamer TFLite filter A/B (last build)

G-8: nnstreamer BUILD for one leaf (TFLite2 filter, proxy 937,594 B; constructor-
registered subplugin opened BIND_LOCAL; 0 missing providers; edgetpu off on ARMv7l;
in-package unittests usable). eventsystem NOT_BUILD (0 B), dali3-extension NOT_BUILD
(61 KB, no device-free test). G-9 = A/B on the filter with Baseline==published +
unittests pass-set equality under QEMU. Rollout closes after G-9; then method summary.

### 2026-12-18 G-9 accepted; dynsym rollout closed

G-9 nnstreamer TFLite filter PASS (ELF −1,182,300 B, RPM −190,688 B; 31/31 unittests
identical pass sets). Rollout closed with 5 packages: ELF −14,077,484 B, runtime RPM
−2,296,512 B (E4, host + QEMU, no device). Method summary:
`DYNSYM_ROLLOUT_SUMMARY_2026-12-18.md` (solution first; rules, gates, results, 3 owner
items). New lead: libinference-engine-tflite.so and the nnstreamer TFLite filter each
embed a static TFLite copy (~6.3 MB .text each) → candidate read-only check of a shared
TFLite runtime; not started, needs user decision.

### 2026-12-18 Next plan reviewed; I-1 ICF v2 package build issued

User asked for a follow-up plan from last week's "下周计划": done = dynsym (exceeded), Clang
option regression; not advanced = ICF v2 package build, shared helper 2nd component,
Kernel DCE; waiting = owners (fork launch model, kdbus), user (ICF upstream, research end).
Order agreed: I-1 ICF v2 package build first (user wants it finished today), then TFLite
duplicate read-only check; device items batched into one future window (ask user first).
I-1 = `pm/CODEX_TASKS_2026-12-18_ICF_V2_PACKAGE.md`: dali3-adaptor (source of all 10 O2 Dali3
inputs); stock LLD identity → Baseline==published → static L0/L2 LLD → L0 relink equivalence
gate → Candidate via `--ld-path` → fold audit, ABI, QEMU dlopen, H1 probe with L2.

### 2026-12-18 Same-day batch replaces I-1 for today

User: I-1 (dali3-adaptor builds) won't finish today; wants tasks that can land in this
week's report. Issued `pm/CODEX_TASKS_2026-12-18_TODAY.md` in the one LLVM/LLD session,
sequential: T1 duplicate static TFLite read-only check; T2 = I-1 step 0 (does the shipped
LLD default to Safe ICF without the EHABI fix?); T3 Clang option all-green (llvm-dis,
llvm-objcopy) + export 5 dynsym spec patches to patches/12–16. I-1 builds move to next week.

### 2026-12-18 T1–T3 accepted

- T1 (`e50e4f0`): SAME_SOURCE — both TFLite plugins link the same
  `tensorflow2-lite-devel 2.18.0-1` static archive (SHA `9752b1e5…`), 1,040 shared members
  (~6.29 MB .text each); no shared TFLite runtime is published; net estimate of one shared
  runtime ≈ 4,440,271 B (static scenario, generous 1.9 MB overhead reserve). Owners:
  tensorflow2 (add shared runtime + SONAME), inference-engine-tflite (`CMakeLists.txt:13`),
  nnstreamer (`tensor_filter/meson.build:190,249–254`).
- T2 (`ad4f98f`): official LLD has none of 03/04/05/05b; ICF off by default → shipped
  products not exposed to the EHABI misfold; ICF gain not in official toolchain. Executing
  GBS linker is accel x86 `/emul/usr/bin/lld` `95c7d1da…`. I-1 task updated (L0/L2 from
  llvm-22.1.8-1.8 SRPM; optional 3b counts misfolds with 03-only).
- T3 (`b557ee3`): Clang option all-green — Baseline and L6 both 1,227 PASS / 0 FAIL on 1,402
  Driver tests; option test 1/1. Dynsym patches exported as `patches/12–16`, 46 maps SHA-checked.

### 2026-12-18 Weekly frozen; I-1 issued

User: the 12-18 weekly content is final; everything from now on counts toward next week's
report (12-25). I-1 (ICF v2 dali3-adaptor package build, `pm/CODEX_TASKS_2026-12-18_ICF_V2_PACKAGE.md`
with the T2 update `82cfb75`) issued now to the LLVM/LLD Codex session.

### 2026-12-18 I-1 Baseline gate FAIL → I-1b

I-1 (`148b0bc`): 9/10 ELF identical to published; `libdali3-adaptor.so.3.0.0` differs in
.text/.rodata/.data/.data.rel.ro; 14 links all accel LLD 95c7d1da; 7 link outputs not kept.
I-1b: diagnose the difference with published debuginfo (A nondeterminism / B input / C link);
stop on B/C; on A switch to object-identical relink A/B on a kept Baseline build root
(9 other ELF identical to published + L0 replay identical for all 14 links), then L2 (and L1).

### 2026-12-19 I-1b accepted; I-2 patch-set cleanup issued

I-1b: Baseline drift = `__DATE__/__TIME__` in `dali-adaptor-version.cpp:31` (class A).
Object-identical relink A/B on 14 dali3-adaptor links: ICF v2 (03+04+05+05b) vs official
(ICF off) ELF −219,616 B (.text −115,232; extab −91,072; exidx −13,072); 2,311 folds all SAME;
03-only gives 36 wrong merges; strict ELF ABI 14/14; H1 test PASS. QEMU RTLD_NOW 7/10 on both
arms (pre-existing: feedback plugin missing libfeedback DT_NEEDED; 2 imports hidden in main lib)
→ owner item. Our patch set is not self-contained: 05 needs a prerequisite missing from 04, and
05 has a narrowing conversion Clang rejects → I-2 adds 04a/05a, full check-lld, replay identity.

### 2026-12-18 — I-2b accepted (`16ff7b6`)
- 03a pins `--icf=none` in 5 RUN lines of 2 ARM layout tests; folded filler sections had no symbols. check-lld 2,559/0/625. ICF v2 patch stack 03→03a→04→04a→05→05a→05b is self-contained and green.
- Next: ICF v2 device exception-path test joins the next device window (user books board). Then next-week items: TFLite shared-lib proposal, 4-item defect handoff, shared helper 2nd component, dynsym allowlist tool.
- Y-1 issued (dynsym allowlist tool): one script + per-package configs must regenerate all 46 published maps byte-identically; step 0 inventories private inputs, STOP if a rebuild would be needed. Task: `pm/CODEX_TASKS_2026-12-19_DYNSYM_TOOL.md`. In parallel PM writes the TFLite shared-lib proposal and the 4-item defect handoff note.
- PM drafts (uncommitted, awaiting user OK to commit/relay): `proposals/TFLITE_SHARED_RUNTIME_PROPOSAL_EN.md` (≈4.44 MB static estimate, not additive with dynsym), `proposals/COMPONENT_DEFECTS_HANDOFF_EN.md` (4 items: tflite TFL3 offset, nnfw loss, webapi picojson long, dali3 3 plugins).

### 2026-12-19 — Gerrit sandbox `lld-qb-icf` vs our ICF v2 stack (PM read-only check)
- Live heads (ls-remote 12-19): `sandbox/liushanshan/lld-qb-icf` = `96bcbbe6` (on `2c661e1c`); `sandbox/liushanshan/lld` = `084458e8` (2 Orderfile commits on `2c661e1c`); `tizen_base` = `67192b4e`.
- `96bcbbe6` changed lines are identical to `patches/03` (only the format-patch `--` trailer differs). The branch has **only 03**: none of 03a/04/04a/05/05a/05b. That is the I-1b "L1" configuration (dali3-adaptor: 36 wrong folds) and the one QB-built in Nov (Base 20261125.131555, QB 1246356; LWE EHABI audit 12-03: 35 groups with mixed unwind entries).
- `lld/ELF` is identical between `2c661e1c` and `tizen_base` `67192b4e` (only lld CMake hybrid-link changes). The full stack 03→05b applies cleanly (`git apply --cached`) on both `lld-qb-icf` and `tizen_base`.
- Y-1 not yet sent to Codex (user, 12-19). Next: user decides whether to QB-build ICF v2 (new sandbox branch = lld-qb-icf + 03a..05b, push by user).
- I-3 issued (`pm/CODEX_TASKS_2026-12-19_ICF_V2_SANDBOX.md`): user authorized direct fast-forward push of 6 commits (03a..05b) onto Gerrit `sandbox/liushanshan/lld-qb-icf` (no review, no new branch). Gates: remote head still 96bcbbe6, check-lld 0 fail, dali3 14/14 relink = L2. QB stays with the user.
- I-3 result (`1cc9945`): 6 commits `0fd931df`…`ad5c49d7` on 96bcbbe6 (local worktree `experiments/phase3b-quickbuild/i3-scratch-2026-12-19/source`); check-lld 2,559/0/625; dali3 14/14 relink = I-1b L2 (git-tree lld is behavior-identical). Push BLOCKED: push URL user `liushanshan` but `~/.ssh/config` Host review.tizen.org forces user lhmax2025 key (IdentitiesOnly) → publickey denied. PM accepted validation; push left to the user (credential choice is the user's).
- 12-19 user pushed I-3 series: `sandbox/liushanshan/lld-qb-icf` = `ad5c49d75026` (6 commits on 96bcbbe6; Gerrit only warned on subject length).
- QB plan (user runs QB): Nov ICF QB inputs (Base 20261202.015614 / matched baseline 1247737 snapshots 20261203.*) are offline (404), so no strict 3-way with Nov images. New matched pair on reference Base `tizen-base-toolchain_20261214.053108` + Unified `tizen-unified-toolchain_20261214.135307` (same pair as package work): arm A llvm=`2c661e1c` (no-opt anchor), arm B llvm=`ad5c49d7` (v2); only llvm overridden; Base Full (must rebuild x86_64 llvm + qemu-accel), Unified Full, headed armv7l. Nov precedent: Base with llvm=96bcbbe6 on a tools-subpkgs-era Base built OK (QB 1246356). After build: Codex I-4 checks identity (only llvm differs, accel ld.lld traces to arm's x86_64 llvm), ELF pairs, size, image-level EHABI fold audit.
- Y-1 accepted (`33260d4`): one 391-line tool + 5 configs regenerate 46/46 published maps byte-identically, repeat run identical; configs hold only entry names (webapi XW_Initialize, nnstreamer GModule hooks), rule switches keep the old per-package differences.
- I-4a issued (`pm/CODEX_TASKS_2026-12-19_ICF_IMAGE_TOOL.md`): image-level ICF check tool (pairing/size, debuginfo fold groups, EHABI audit, accel linker identity) regression-tested on the local November pair (1247737 vs 1246356: 2,838/1,983/855/561; LWE 994 groups 959 SAME/35 DIFFERENT), so I-4 runs fast once the QB pair lands. Shared helper 2nd component deprioritized: image ceiling only ~735 KB over 594 ELF, top package pipewire-libs 54 KB.

### 2026-12-23 — QB 1264870 (arm B, ICF v2) enlightenment `%check` failure
- Arm B Base `tizen-base-toolchain_20261219.095110` (manifest llvm = `ad5c49d7`, llvm-22.1.8-2.1, accel 0.4-1.3); Unified `20261222.074058`. enlightenment-0.20.0-tz11_5.1.1 `%check`: 1,570/1,617 pass, 47 fail, all e_profile suites (first: tc-e_profile_capture.cpp:746 count 4≠3; then `*_prepare()` false).
- Official 20261214.135307 (Base 20261214.053108, llvm 1.7): same package 1,617/1,617. Arm B differs by ICF v2 AND the older 2c661e1c base; arm A not published yet.
- E-1 issued (`pm/CODEX_TASKS_2026-12-23_QB_ENLIGHTENMENT.md`): reproduce in GBS, relink matrix (own lld + --icf=none / L0 / L1 / L2), find the fold via --print-icf-sections + --keep-unique bisect, classify (LLD bug vs source relies on address identity), no fix applied.

### 2026-12-23 — E-1 accepted as reproduction FAIL (`3c997ec`)

- Local GBS with the exact B-arm inputs (265/265 NVR, llvm `ad5c49d7`, default Safe ICF active via accel lld) passes 1,617/1,617. The QB failure does not reproduce.
- PM: the 47 QB failures are 1 primary failure plus 46 cascade failures. The primary one is `CoalescesConsecutiveNoopSpansUntilActiveOrFreeze` (`tc-e_profile_capture.cpp:746`, count 4 vs 3). It exits before `capture_clear`, so every later `prepare()` returns false. The test clock is injected and deterministic, which points to a concurrency or state-leak issue on the QB worker, not to ICF.
- Next: the user rebuilds only enlightenment in QB 1264870. If it passes, the failure is intermittent and does not block the arm B image. If it fails again → E-2 stress/attribution (not issued).

### 2026-12-23 — I-4a accepted (`b42f0cb`)

- The image ICF tool (`tools/icf_image_check/`, 1,124 lines) reproduces the Nov pair exactly: pairing 2,838/1,983/855/561 and LWE 994/6,863, 959 SAME / 35 DIFFERENT.
- Debug coverage of the Nov pair is only 8/855 changed ELFs; I-4 needs a planned debuginfo download (30 GiB+).
- Linker identity for the Nov Bases is BLOCKED (404). The smoke check on Base 20261214.053108 passes.
- Blocker for I-4: both QB images. Arm A is not built. Arm B is waiting on the enlightenment rebuild (Partial, Base 20261219.095110 + Unified ref 20261214.135307, enlightenment@f0718da8).

### 2026-12-23 — User: stop spending time on ICF QB; return to LLVM/LLD optimization

- ICF QB image validation is **parked**. E-1b (`9c05714`) is not to be sent. The ICF v2 stack stays in sandbox `lld-qb-icf` = `ad5c49d7`. Package-level evidence (dali3 −219,616 B, 0 wrong merges) and the image tool (I-4a) are kept for later.
- PM presented the full results summary and the remaining directions to the user. Recommended next (offline first):
  1. Link-flag gap census: ELFs not linked by our LLD, packages that override the default LDFLAGS, 64 KiB `p_align` padding.
  2. Chromium/WebEngine step 1 (GN args + dirty-page classification).
  3. ARM-mode → Thumb-2 census (asm vs compiled).

  Device window and Kernel DCE stay on the list, pending a board or an intranet machine. Awaiting the user's choice.

### 2026-12-23 — E-1b accepted (`cc203da`); ICF QB line parked

- The 1266117 Expansion Error does not reproduce locally on any of the 3 arches, and the `build.conf` is identical, so the cause is QB-side and UNKNOWN.
- The local B-toolchain build passes `%check` 1,617/0, the second local pass.
- Resume option, when the user wants image validation: Unified Full on Base 20261219.095110 / Ref 20261214.135307.

### 2026-12-23 — K-1 accepted (`f8d1be7`)

- **Coverage.** Official headed armv7l 20261214.135307 has 2,838 ELFs. Our LLD links 77.3% of them by count but only **51.6% by bytes**. Chromium alone (vendor LLD 22.0.0) is 157 MB; "unknown" ELFs are 110 MB, mostly LLD-like layouts without a marker.
- **RELR.** No ELF in the official image uses RELR. Relative-relocation tables total 18.43 MB:
  - 7.16 MB in our-LLD ELFs, covered by Guarded RELR;
  - **7.72 MB recoverable in Chromium alone**;
  - 2.91 MB in unknown ELFs (LWE 1.24 MB, tts 0.84 MB).
- **Default-flag gaps.** These are small: 64 KiB alignment 0 B, `.hash` 48.8 KB. GC and LDFLAGS gaps are confined to small libraries and were not measured.
- **Recommended next.** Chromium step 1 offline, now including RELR feasibility and exact bytes.

### 2026-12-24 — W-1 accepted (`d72ecce`)

- **Linker origin.** Chromium is linked by a prebuilt vendor Clang/LLD 22.0.0 `efe9a8c954` shipped inside the SRPM: `tizen_src/buildtools/llvm-22/bin`, selected by `tizen_features.gni:44-49`. The system llvm 22.1.8 does not take part. This is why our LLD patches never reach Chromium.
- **RELR.** It is off because the GN enables it only for ChromeOS/Android. The vendor LLD supports `-z pack-relative-relocs`. Savings: libchromium-impl −7,277,208 B, v8 −225,332 B, node −199,756 B; the 15-ELF total is 7.72 MB. The fix is one ldflag, which needs an intranet rebuild.
- **Dirty pages.** All 1,452 relocated pages = G0's 1,452 measured Private Dirty pages. RELR does not cut dirty pages, only file size, clean PSS and load work. vtables dominate 744 pages (51%). The relative-vtable upper bound is 728 pages = 2.98 MB per process.
- **Other levers.** ThinLTO link step is `--lto-O0` (Chromium default); ICF, gc-sections and hidden visibility are already on; unwind tables are 5.33 MB exidx, kept on purpose.
- **Next.** Rebuilding Chromium on the intranet machine is the user's call: RELR first (single variable), then relative vtables, then a device check against G0.

### 2026-12-24 — V-0 accepted (`339210b`)

- **Relative vtables on Tizen ARM32 are possible only as a whole-package C++ ABI switch.** The GN set is `use_relative_vtables_abi=true use_custom_libcxx=true use_system_icu=false icu_use_data_file=true`, with no component build and no CFI. Node/V8 must also move to the same ABI.
- **Keeping the system libstdc++ and ICU is incompatible.** The ARM32 probe showed relative slots read as offsets where libstdc++ stores absolute pointers.
- **Bound and costs.** The bound stays at 728 pages, 2.98 MB per process. The costs (libc++, bundled ICU and `icudtl.dat`, plus PLT/GOT at DSO edges) are NOT_TESTED.
- **PM decision.** This is an owner proposal, not LLVM/LLD project work. The Chromium item in our scope is the RELR one-ldflag rebuild (intranet, user decides).
- **Next.** Codex runs U-1: attribute the unknown-linker ELFs.

### 2026-12-24 — U-1 accepted (`1cbfeec`)

- **Coverage.** Of K-1's 339 unknown-linker ELFs, 289 are ours (debuginfo marker or log proof). Our LLD now covers **87.46% of ELFs** (was 77.3%) and **58.52% of bytes** (was 51.6%).
- **The rest of the 339:**
  - 29 prebuilt blobs: tts/stt/vc engines, 0.90 MB RELR;
  - 6 GNU-ld;
  - 1 vendor LLD (`libchromium-ewk.so`);
  - 14 still unknown, 28.5 KB RELR.
- **RELR split.**
  - 1.81 MB is Guarded-RELR candidates (LWE 1.24 MB). This is most likely already inside the earlier −6.78 MB image result, so it is an accounting correction.
  - 0.16 MB is our-LLD executables (the guard is DSO-only).
  - 0.91 MB needs other owners, TTS 0.84 MB.
- **Reconciliation.** 2,903,004 B is the right total; K-1's 2,913,504 B came from a different grouping.
- **Next.** RELR census work is done. Remaining actions are owner/intranet: Chromium ldflag (7.72 MB), TTS blob relink (0.84 MB).
