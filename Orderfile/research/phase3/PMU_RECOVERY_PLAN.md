# ARMv7l RPi4 PMU 恢复与准入

| 路径 | 当前决策 | 最小解阻条件 |
| --- | --- | --- |
| 硬件 PMU 与正式 FFmpeg A/B | **HOLD** | 在获准设备或镜像上验证 A72 PMU、普通用户硬件计数和 L3.1 的 6 对 pilot，再提交正式 A/B 准入。 |
| Software-only FFmpeg A/B | **CONDITIONAL GO，仅探索** | 独立获批，完成软件测量预检及独立 pilot 后再定量。 |
| ARM32 Temporal Runtime | **CONDITIONAL GO，独立功能验证** | 独立获批，锁定匹配的 Clang、Compiler-RT 与 ARM ABI，生成并消费真实 Temporal Profile。 |

本轮交付恢复方案和证据。当前运行的 Clang/LLD 22.1.8 内核缺少 A72 PMU 驱动，设备树已有对应节点和 IRQ 描述。 [根因与证据](PMU_ROOT_CAUSE_ANALYSIS.md)

## 1. 最小恢复路径

1. **优先复用已验证 PMU 的 ARMv7l RPi4 镜像或设备。** 由设备负责人确认其可用性、用途和回退。冻结镜像、内核 Build ID、DTB、模块及用户态依赖。历史正例可用于定位候选镜像。镜像变更后，用同一已恢复的系统运行 R-A1 与 R-A2，并重新验证动态依赖和实际加载的库，避免把跨镜像差异带入 A/B。
2. **必须保留当前 LLVM 镜像时，申请单项内核配置修订。** 以当前 Tizen 内核 revision 及非 RT 打包入口为基线，在 `arch/arm/configs/tizen_bcm2711_defconfig` 启用 `CONFIG_ARM_PMUV3=y`，保留原有 LLVM 版本、驱动代码与 DTB。此项是内建布尔开关，修订后需要发布匹配的 ARMv7l 启动内核和模块。若发行分支已有可验证的等效改动，复用该配置变化。检查最终 `.config`、驱动符号或启动载荷、DTB 哈希、Kernel Release、模块 vermagic 和 MODVERSIONS CRC。上次单开关构建保留了相同 DTB。 [配置链与历史单开关对照](PMU_ROOT_CAUSE_ANALYSIS.md)
3. **把 DTB 变更留给有直接证据的故障。** 先以相同 DTB 验证驱动绑定和中断。如果内建驱动存在而 probe 失败，再用错误日志、运行树、GIC 中断描述和可用 CPU 清单定位到具体差异。只有发现绑定或 IRQ 描述问题才提出针对性 DTB 修订。当前证据支持保留 DTB 和原 perf 权限。

| 风险 | 检查和回退 |
| --- | --- |
| 启动或模块不兼容 | 冻结当前获批启动介质和原镜像、内核、DTB、模块清单。待设备方明确恢复流程并预留串口或其他已验证恢复路径后，再安排换镜像。相同 `uname -r` 仍需核对 Build ID 和模块 ABI。一次回退恢复同套有效产物。 |
| IRQ 和 watchdog 行为变化 | 启动后检查 PMU probe、四核中断映射、overflow 与启动日志。PMU 初始化成功会触发 lockup detector 重试，需观察有无中断风暴和 watchdog 异常。 [内核 PMUv3 初始化第 1429–1443 行](https://review.tizen.org/gerrit/gitweb?p=platform/kernel/linux-rpi.git;a=blob;f=drivers/perf/arm_pmuv3.c;hb=42aeefac58edeb081aff440f0b60be71cbe49755#l1429) |
| 更换系统影响 A/B 归因 | 同一设备、同次冻结内核、镜像和依赖做配对。重新核对 ELF Build ID、SHA256、DSO 映射、oracle 和回退。镜像之间的数值差异仅用于预检。 |
| 驱动可用但事件不可靠 | 分批探测 cycles、instructions 和可选 cache/TLB 事件，记录映射、权限、计数及 enabled/running。使用专门的 overflow 探针核查中断，保留权限及事件拒绝的实际 errno。 |

## 2. 硬件 PMU 复验和正式 A/B 准入

1. **匹配启动。** 实机报告 ARMv7l、预期 kernel release 和 GNU Build ID。核对 `/sys/bus/platform/devices/pmu/driver` 绑定 `armv8-pmu`，事件源出现 `armv8_cortex_a72`，保存 boot probe 结果。对预定试验使用的各 CPU 复验计数，固定进程或解码线程的 CPU 亲和性。
2. **普通用户验证。** 在未来 A/B 使用的同一身份、作用域和 `:u` 过滤下，运行有足够负载的进程级探针。cycles 与 instructions 均需真实打开、返回非零，`time_running/time_enabled` 至少 98%。使用独立、短且受控的 cycles overflow 采样核对真实 IP 和对应 PMU IRQ 增量。IRQ 可见性不足时记为 UNKNOWN，另行取得观察证据。L1I/iTLB 单独验证，失败时机制指标保持 UNKNOWN。 [既有 syscall 探针](evidence/l3.1/pmu-probe.stdout.txt) · [L3 事件口径](PHASE3_L3_EXECUTION_PLAN.md)
3. **恢复 L3.1。** 完成隔离加载与回退、T1/R1/R2/H1 oracle、真实首帧 marker、对称冷暖缓存、温控和内存取样后，再进行 6 对 pilot。冻结启动与稳态的独立收益门槛。最高权重增距的 CABAC 边优先在 T1 与 H1 检查 cycles/frame、instructions/frame、ns/frame，同时记录是否有 I-cache/iTLB 证据。设备和预检不合格时保持 HOLD。 [现有 L3.1 拟定门禁](PHASE3_L3_PREFLIGHT_REPORT.md#4-分开登记的正式收益门禁)

## 3. Software-only A/B 独立准入

已有 `task-clock:u` 和主次页错误可打开的直接证据。解码工作负载的 FFmpeg 装载、cache 状态、真实首帧 marker 和内存测量窗口在 L3.1 尚未核验。获得独立授权后，先按相同的 R-A1/R-A2 配对完成四项 oracle、隔离加载审核和回退，再验证进程时钟、热状态、任务故障和映射取样，最后执行 6 对探索性 pilot。沿用原先的配对、分层、热降频判据与无效对处理，单独冻结软件指标的统计门槛。 [L3.1 预检](PHASE3_L3_PREFLIGHT_REPORT.md) · [配对设计](PHASE3_L3_EXECUTION_PLAN.md)

| 评估项 | 可用口径与门禁 |
| --- | --- |
| 启动耗时 | T1/H1 冷态的实际首帧 marker 是主要口径，冷暖分开。沿用预登记的拟定门槛，至少一个主层的同时区间上界 ≤−1%，其余首帧层的非劣上界 ≤+1%。缓存状态无法确认的层只保留描述。 |
| 稳态、CABAC | 记录 T1/R1/R2 以及 H1 warm 的 ns/frame、task CPU time/frame 和页错误。探索性稳态可按 T1 ns/frame 上界 ≤−1%、各纳入工作负载的 ns/frame 非劣上界 ≤+1% 提交独立结果。CABAC cycles/frame、硬件 IPC 和 cache/TLB 机制均为 UNKNOWN，正式稳态准入仍 HOLD。 |
| DSO Code RSS | 同一取样点、按实际可执行文件映射求和，拟定 ON−OFF 单侧上界 ≤16 KiB，即四个 4 KiB 页。映射无法精确分离 `.text` 时使用 DSO code-mapping RSS 名称。 |
| 进程组 PSS | 另行合计同一取样点 `smaps_rollup`，拟定 ON−OFF 单侧上界 ≤max(1 MiB, OFF 的 2%)。若 pilot 噪声超出容差，先调整取样或保留 INCONCLUSIVE。 |

## 4. ARM32 Temporal Runtime 独立准入

LLVM 22.1.8 的 Temporal 插桩通过运行库为首次访问写入进程内顺序计数，无需 CPU 硬件 PMU。Phase 2 已确认，保留 sysroot 只安装了 Clang，而公开匹配的 `compiler-rt` RPM 提供 `/usr/lib/clang/22/lib/linux/libclang_rt.profile-arm.a`。已检查归档 ARM EABI5、Thumb-2 及时间戳符号。真实插桩链接、loader、raw profile 写出仍待验收。 [ARM32 Runtime 产物与既有方案](../phase2/ARM32_TEMPORAL_RUNTIME_GAP.md) · [LLVM 22.1.8 时间戳实现第 21–31 行](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/compiler-rt/lib/profile/InstrProfiling.c#L21-L31)

1. 锁定 Clang/LLD、匹配的 Compiler-RT archive、sysroot、resource directory、目标 triple、loader 和 base AAPCS/softfp 约定。用 `-###` 和实际 link map 对齐 archive 路径及成员，保存 ELF 属性、ABI 和哈希。
2. 获准后用两个 `noinline` 函数建立相反的首次访问次序，保留一个未调用函数。仅用单线程小程序，在匹配的 ARM user-mode runner 或获准板上正常退出。每个进程单独输出 `LLVM_PROFILE_FILE`，重复检查两种相反顺序，保留无 Temporal 或缺库对照。该程序的运行结果用于插桩功能验收。
3. 用同版 `llvm-profdata` 固定输入顺序、reservoir、trace 长度和线程数，执行 `merge`、`show --temporal-profile-traces`、`order`。验收两种首次观测次序、无重复首次访问、未调用函数缺席，以及同一组 raw 输入的索引 profile 和顺序文件可复现。之后再独立决定真实组件试验。 [Phase 2 Runtime 最小实验](../phase2/ARM32_TEMPORAL_RUNTIME_GAP.md) · [合成 profile 验证](../phase2/TEMPORAL_PROFILE_VALIDATION.md)
