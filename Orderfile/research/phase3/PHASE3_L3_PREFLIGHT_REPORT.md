# FFmpeg CDSort L3.1 Preflight & Pilot

2026-12-02。**预检结果 `FAILED_HARDWARE_PMU`，实机正式 A/B 准入 `HOLD`。** 授权设备已确认是 ARMv7l Raspberry Pi 4。该设备当前内核未向普通解码用户态提供本次要求的 cycles/instructions 事件，四个硬件事件调用均返回 `ENOENT`，三个软件对照可打开并计数。按停止门禁，R-A1/R-A2 尚未部署，计划 6 对 pilot 中 **0 对启动**。 [预检回执](evidence/l3.1/preflight-receipt.json) · [原始 PMU 输出](evidence/l3.1/pmu-probe.stdout.txt)

## 1. 已完成的设备和制品核对

| 项目 | 结果 |
|---|---|
| 指定目标 | Raspberry Pi 4 Model B Rev 1.5，`armv7l`，32-bit 用户态，4 KiB 页，kernel 6.12.80。设备地址仅留受控收据。 |
| ELF | 主机复核两份冻结 ELF 的 SHA256 与 L2 一致。OFF 的 Build ID 为 `9d619e93c73f382f526b1ba153cdb5095dcd080a`，ON 为 `7aa9121102477a7eb55c96b6dd4fa8928e6792e1`。两者都是 ARM EABI5 softfp。固定对照 `libavutil.so.60` 的 SHA256 与 L2 清单一致。 |
| 设备依赖盘点 | 设备存在 ARM loader、glibc 2.40、GStreamer 1.24.11、系统 `libavcodec.so.62`/`libavutil.so.60`，以及 gst-libav、MP4 demux 和 H.264 parser 插件。系统库与 L2 参考版本的文件身份可以不同。A/B 的实际装载映射、符号解析及同依赖验证因先到的 PMU 停止条件保持 UNKNOWN。 |
| 观察权限和温控 | 普通会话可读自身 `smaps_rollup`、温度、governor、当前频率和电压告警。初查温度 43.816 °C、`schedutil`、电压告警未置位。它们是闲置盘点记录，不能代替 FFmpeg 计时窗口量测、进程组 PSS 或热稳定性。 |
| 清理和恢复 | 只临时部署自有 PMU 检测程序。首次暂存使用了 noexec 的临时挂载，传输文件的访问控制标签也使普通会话无法删除它。随后改用独立可执行目录并验明探针 SHA256，以普通用户完成测试。执行目录已移除。只为移除首次暂存的探针文件短暂启用设备调试 root，并恢复原普通会话。两处目录均已验证不存在，governor 和四个系统 ELF 的前后 SHA256 一致。FFmpeg 变体的加载回退演练未开始。 |

[既定部署输入和回退](PHASE3_L3_EXECUTION_PLAN.md#1-冻结的部署输入和回退) · [OFF 哈希](evidence/links/R-A1/r1/hashes.json) · [ON 哈希](evidence/links/R-A2/r1/hashes.json)

## 2. PMU 停止条件

设备的事件源清单只有 `breakpoint`、`kprobe`、`software`、`tracepoint`、`uprobe`。使用独立 ARM 探针在 CPU 3、普通调试用户、当前任务及 user-space filter 下直接调用 `perf_event_open`，避免把设备缺少 `perf` CLI 与内核事件能力混同。探针编译只涉及该测试程序，复用已存在的工具链及 libc 输入。 [探针源码](evidence/l3.1/pmu_probe.c) · [Linux 事件 ABI](https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/perf_event.h)

| 事件 | 结果 |
|---|---|
| `task-clock:u` | OPEN_OK，1,009,685 ns，enabled/running 均为 1,009,685 ns |
| `cycles:u`、`instructions:u` | OPEN_ERROR，errno 2（ENOENT） |
| `L1-icache-load-misses:u`、`iTLB-load-misses:u` | OPEN_ERROR，errno 2（ENOENT） |
| `minor-faults:u`、`major-faults:u` | OPEN_OK，分别运行 1,136,333 / 754,278 ns；微探针内观测计数均为 0 |

软件对照的计数只覆盖探针自己的短循环。硬件事件不可用的内核或镜像层根因仍为 UNKNOWN。历史设备的 PMU 收据不可直接用于这台设备，软件 task-clock 也无法交付 CABAC 的硬件 cycles/frame。 [原始 PMU 输出](evidence/l3.1/pmu-probe.stdout.txt)

## 3. Pilot 结果和未完成的预检

T1/R1/R2 的历史参考值和公开 H1 的 25 帧参考 oracle 已在准备阶段冻结。此次停在 PMU 门禁，设备上的四项 A/B oracle、首帧 marker、对称冷暖缓存、FFmpeg 实际装载、逐轮温控和 RSS/PSS 均未验证。原始配对表只有表头，统计状态记录为空值；无法估计测量噪声、CABAC cycles/frame、ns/frame、置信区间或正式样本量。L2 的 CABAC 分支位移仍是静态风险线索。 [原始配对表](evidence/l3.1/PILOT_RAW.tsv) · [统计状态](evidence/l3.1/PILOT_STATISTICS.json) · [CABAC 布局和 oracle](PHASE3_L3_EXECUTION_PLAN.md#4-最高权重-cabac-边的独立判读)

## 4. 分开登记的正式收益门禁

下表是下一次获准预检的**拟定**门禁，当前无 pilot 噪声估计。通过功能、ABI、加载、回退和测量能力后，用新的有效 pilot 验证精度，正式 A/B 前一次性签定。使用锁定的配对 ON/OFF log 比及区间，热降频和技术失败按原计划整对处理。

| 决策 | 拟定判据 |
|---|---|
| 启动收益 | 在预登记的 T1/H1 cold 首帧主层中至少一层同时置信区间上界 ≤−1%，其余首帧 cold/warm 层非劣上界 ≤+1%。以 plan 中相同的多重比较控制计算；未核验 cache 状态的层只作描述。 |
| 稳态收益 | 在预登记的 T1 稳态 ns/frame 主层，上界 ≤−1% 才可称稳态提升。T1/R1/R2 的 ns/frame 和 cycles/frame 非劣上界 ≤+1%；H1 warm batch 的 ns/frame、cycles/frame 单独受相同护栏约束。任一必需 CABAC 层未能测量，则稳态准入 HOLD。可将已满足条件的启动结论单列。 |
| DSO Code RSS | 按同一固定取样点、同一 SONAME 的真实 executable file mappings 汇总。用 ON−OFF 的**绝对**配对差，建议单侧上界 ≤16 KiB（已确认 4 KiB OS 页上的 4 页）。VMA 覆盖无法精确分离 .text 时保留 DSO code-mapping RSS 口径。若 pilot 噪声大于容差，先改进取样或保持 INCONCLUSIVE。 |
| 进程组 PSS | 单独使用同一取样点的各进程 `smaps_rollup` 汇总。建议 ON−OFF 的单侧上界 ≤max(1 MiB, OFF 基线的 2%)。不能以进程组 PSS 容差代替 DSO Code RSS 的页级门禁。 |

**重新准入条件。** 在另行批准的 ARMv7l 设备或镜像上，普通解码用户需证明硬件 cycles/instructions 实际计数；随后验证隔离加载、回退、四项 oracle、首帧 marker、缓存与内存口径，再执行 6 对 pilot。I-cache/iTLB 仍不可用时只保留 UNKNOWN 的机制诊断。当前推荐维持 L2 OFF 作为后续实验的回退参考。正式 A/B 尚未获准执行。 [L3 计划](PHASE3_L3_EXECUTION_PLAN.md)
