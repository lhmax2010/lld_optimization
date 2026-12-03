# System Memory Hotspots — 设备证据范围

**2026-12-03 最新设备数据：** `.13` RPi4 当前 headed 镜像三轮 Idle 快照已完成；稳定 51 进程 cohort PSS 为 270,157/270,484/270,736 KiB。实测 [ELF TOP 30](g0/run_20261203_root/elf-hotspots-top30.csv)、[进程 TOP 30](g0/run_20261203_root/process-hotspots-top30.csv)及[方法/局限](g0/run_20261203_root/REPORT.md)覆盖下面的历史 BLOCKED 状态。最高 ELF PSS 是 Chromium `libchromium-impl.so` 21,840 KiB；libgeocoding、LWE common、nsjail 在此 Idle 未映射。

**2026-12-03 最新状态：BLOCKED。** `.13` 已连接并确认 headed ARMv7l 镜像，但 `owner` 无法读取系统 PID 的 `smaps_rollup`/`maps`，完整系统快照仍为 0，真实热点排名未产生。见 [新准入报告](g0/run_20261203/REPORT.md)。下方 2026-12-02 条目保留历史连接状态。

**G0 更新（2026-12-02）**：授权地址 `192.168.108.13:26101` 无法连接；SDB 仅列出未经核实的 `.26`。本轮 0 次设备 `/proc` 快照，System PSS 等仍 BLOCKED。证据见 [G0 准入报告](g0/REPORT.md)。

**系统级状态：BLOCKED。** 保存的真机证据只有 2026-11-24 RPi4 私有目录内 geocoding Baseline/Candidate 各 10 个独立测试进程。没有同一时刻的全系统 PID 列表、所有 PID 的 smaps、文件 inode 对应关系或实际业务进程映射数，因此 System PSS、全系统 Private Dirty、Shared Clean、`.text` RSS、SwapPss 和库被多少进程实际映射都必须记为 **UNKNOWN**。不得将以下单进程值相加成系统值。

## 已实测：geocoding 私有 Pilot

| 样本口径（KiB） | Baseline，n=10 | Candidate，n=10 | 差值 |
|---|---:|---:|---:|
| 测试进程 PSS | 8,354 | 5,378 | -2,976 |
| 测试进程 Private Dirty | 3,324 | 3,324 | 0 |
| 测试进程 Shared Clean | 1,176 | 1,176 | 0 |
| 测试进程 SwapPss | 0 | 0 | 0 |
| 目标文件映射 PSS | 4,576 | 1,600 | -2,976 |
| 目标文件映射 Private Dirty | 1,524 | 1,524 | 0 |
| 目标文件映射 Shared Clean | 0 | 0 | 0 |
| 目标文件可执行映射（`r-xp`）RSS | 8 | 8 | 0 |

这些数来自已保存 [memory-raw.csv](../relr_device_pilot/execution-01/memory-raw.csv) 与逐 VMA [memory-maps.json](../relr_device_pilot/execution-01/memory-maps.json)，本轮重新逐样本提取到 [pilot-geocoding-memory.csv](pilot-geocoding-memory.csv) 和 [汇总](pilot-geocoding-summary.json)。每侧均值、中位数、最小/最大值在本轮恰好相同；不能据此推断业务场景没有波动。这里的“`.text` RSS”严格说是**目标 ELF 所有带执行权限的文件 VMA 的 RSS**，该映射也可能包含非 `.text` 可执行节。系统里的其他进程可能共享相同库页；本 Pilot 两侧在私有测试路径，目标文件 Shared Clean=0，不代表正式系统共享状态。

## 真机采集的最小准入

只有用户明确授权设备与空闲窗口后，才能连接 `192.168.108.13` 只读采集。采集前核对 boot ID、架构、内核页大小、镜像/loader/glibc 身份、现有采集器权限、目标设备当前负载与用户指定的时间窗口。不得在窗口外继续采样，不刷机、不重启、不修改服务、库、系统安全设置或 drop_caches。若采集器读取大量 smaps 明显扰动业务，先记录开销并停止扩大范围。

一次性快照应先保存 `boot_id`、单调时钟、`/proc/meminfo`、`/proc/vmstat`，随后枚举可读 PID，逐 PID 保存 `stat` 的 `starttime`、`cmdline`/`exe` 身份、`maps` 与 `smaps`（或 `smaps_rollup` + 选定 VMA 详情），读取后再次核对 PID/starttime。按 `(boot_id, PID, starttime)` 排除 PID 复用；对丢失/字段缺失的 PID 标为 MISSING，不补零。路径按设备/inode 与 ELF 哈希核对，处理 `(deleted)`、符号链接、硬链接、相同文件多 VMA 和匿名映射。共享库“实际映射进程数”是唯一 PID 数，不是 VMA 数。

System PSS = 同一窗口内**成功且身份稳定**的所有进程 PSS 求和；缺 PID 时同时报告覆盖 PID 数和覆盖率，结果标 PARTIAL。Private Dirty/Shared Clean/SwapPss 分别按同样方法求和。`.text` RSS 先按可执行 VMA 收集，再用 ELF PT_LOAD 与文件 offset 交集归属；普通 `r-xp` RSS 只能作为 `.text` 的近似上界。跨 PID 的文件页 RSS 会重复计数，PSS 不能用文件字节乘以 PID 数。进程列表和 smaps 非原子，若窗口中映射/成员变化须标为不完整并保留原始记录。

本轮已获只读采集授权，但现有 `owner` 会话缺少跨进程 `/proc` 读取权限；设备空闲窗口也未充分核验。系统级热点仍为 BLOCKED，不能用私有 Pilot 或静态清单代替。
