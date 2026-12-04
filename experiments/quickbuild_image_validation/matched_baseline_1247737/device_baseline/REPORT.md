# QB 1247737 Baseline 真机测试（RPi4 .25）

**状态：BASELINE_CAPTURED；完整业务功能 NOT_TESTED；RELR / ICF A/B NOT_TESTED。** 本报告只描述 2026-12-03（America/Los_Angeles）在专用设备 `192.168.108.25:26101` 的 Baseline。没有连接 `.13`，没有刷机、替换系统库或修改系统安全配置。此前 `.13` 的 G0 仅用于热点选取，不参与本机 A/B 基线或噪声估计。

> **2026-12-03 显示器条件补充：**用户确认首次采集时 RPi4 未连接显示器。首次采集未记录 DRM connector 状态；虽然原始进程证据显示 homescreen 和 enlightenment 在运行，不能据此证明图形输出工作负载与接显示器时相同。因此下文 Idle 系统内存及图形相关数据只代表当时的**未接显示器条件**，不可直接作为接显示器后 RELR/ICF 真机 A/B 的匹配 Baseline。随后 `.25` 恢复连接且仍为 QB 1247737；已在 HDMI `connected/enabled` 条件下重新采集三轮 Idle 和 geocoding/LWE 独立加载、内存数据。新的接显示器 Baseline 见 [复测报告](display_connected_recheck/REPORT.md)。原始首次数据保留不变。

## 身份与边界

| 项目 | 实测 |
|---|---|
| 镜像 | QuickBuild 1247737，`tizen-unified-toolchain_20261203.094314`，headed ARMv7l |
| 设备 | Raspberry Pi 4，ARMv7l；boot ID `43991648-4db9-43e0-ba71-6c509708917e` |
| 内核 / 页 | `6.12.80-arm-rpi4-v7l` / 4096 B |
| loader SHA-256 | `/usr/lib/ld-linux.so.3`：`d7039e125c02fc92c2432474ff50c9f5eb487be08bda8013035677b8803bfe63` |
| libc SHA-256 | `/usr/lib/libc.so.6`：`c81b7a9460550c3715e6ffdfd490b1afdb43fa7a4a12244fd1c9833c00d9fe97` |
| 权限 | 最初和最终均为 UID 5001；两次只读 G0 采集中临时启用 SDB root，`root off` 返回 0 且 UID 5001 已核实 |

loader/libc 与本次 Baseline inventory 的哈希相符。设备上五个目标 ELF 的实际 SHA-256 亦与 Baseline inventory 相符：geocoding `c905e693aff1fcdadd89f3657c5ddaa7bdbe46bb945b3a1d590aa60f4d88f0ef`，LWE common-impl `82fc3cd6ba1f7b2dbf40b35fba072b61a4a6734039dc1f663ae5fd5121aec391`，nsjail `c6dbd544343088f9a578432fc0e54e779ecfdeb87b8a2aa36f30a8777178da25`，CoreCLR `2ccfe0b365c1a703bc03e91a823215ede939baaa0d80274a0c8ffccb28618c0c`，CLR JIT `9f01cd9578c0e4ac3d44565eb06ae3328d749255b5c78e88ec6b4bf7635d6f65`。原始命令输出与完整快照仅保存在当前 workspace；其哈希见 `raw-evidence-sha256.json`。

## 稳定 Idle：三轮主快照

采集前连续三次 `load1=1.01/1.00/1.00`、runnable `3/2/2`，没有识别到并行实验进程。此 headed 四核镜像空闲时 load1 约 1.1，故专用副本的准入条件固定为 load1 `<1.5`、runnable `<=4`、三次 load1 跨度 `<=0.25`；这是设备采集门禁，不是性能验收阈值。每轮顺序读取 `/proc/meminfo`、`swaps` 及每个 PID 的 `maps`、`smaps`、`smaps_rollup`、`status`。单轮约 12.8–13.0 秒，非原子快照；只对身份和映射稳定的进程作同 cohort 聚合。第一次三轮快照作重复性旁证；进程 PID 随后更替，因此又采集了下面的主三轮。原始 `.txt.gz` 保留本地，不公开进程列表和完整 smaps。

| 主轮 | 有效用户进程 | 稳定 cohort 进程 | cohort PSS KiB | Private Dirty KiB | Shared Clean KiB | 代码 RSS KiB | SwapPss KiB | MemAvailable KiB |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 51 | 49 | 206090 | 171196 | 147488 | 141052 | 712 | 7491844 |
| 2 | 51 | 49 | 206318 | 171396 | 147536 | 141080 | 712 | 7498608 |
| 3 | 50 | 49 | 206558 | 171636 | 147536 | 141080 | 712 | 7477844 |

`cohort PSS` 是已读到且身份稳定的用户进程 PSS 求和，不包含内核页，不能直接称为全机物理内存或最终系统 PSS。`Shared Clean` 和代码 RSS 是跨进程 VMA 的观测总和，**不可作为去重物理页数相加**。第一次三轮的 cohort PSS 是 204949/205182/205386 KiB，说明两组之间有背景状态变化；不能把这个差值归因于任何 LLD 选项。原始每轮值见 `idle-summary.csv`。

| Idle ELF（实际映射进程） | PSS KiB | RSS KiB | Private Dirty KiB | Shared Clean KiB | 代码 RSS KiB | SwapPss KiB |
|---|---:|---:|---:|---:|---:|---:|
| CoreCLR（3） | 428 | 1096 | 84 | 520 | 388 | 0 |
| CLR JIT（3） | 90 | 288 | 0 | 216 | 204 | 0 |

上述为同一文件在三个进程映射的每轮合计中位数，不是每进程值；两组 G0 均相同。geocoding、LWE common-impl 和 nsjail 在 Idle 快照均无映射，因此后续必须用业务或独立加载场景比较。CoreCLR/CLR JIT 的 PID 有变化，不沿用固定 PID。`target-idle-mappings.csv` 保存身份和聚合数值。

## 独立加载与内存基线

设备私有目录 `/opt/usr/home/owner/media/lld-baseline-1247737-2c`（mode 700，普通 owner 账号）只放置两份已有 ARM 探针；上传前后哈希一致。`pilot_probe` SHA-256 `0de539f0d07a32c57dd6956fb4c71547dc1ca1499e268271baddad69f74be6d1`；`loader_smoke` SHA-256 `849b512da440ed9bcff9e21bb794ec211bb23b74d435351a73bb7faa4a5df44e`。每次探针受 15 秒子进程 deadline、2 秒强制收尾、256 MiB 地址空间限制约束；外层另用 `timeout`。探针在计时前预热目标文件，并确认目标文件页 `mincore` 全驻留；其依赖缓存状态未完全证实，故仅称“目标文件热缓存”。计时进程与 smaps 采集进程分开。三个独立进程均返回 0、无崩溃，目标文件映射及不同 ASLR bias 可见。详细参数见 `FROZEN_PLAN.md`。

| 目标 | 性能试验 n | `dlopen` 时延 µs（逐轮；中位数） | 加载 user+system CPU µs（逐轮；中位数） | minor/major fault（各轮） | 内存试验 n | 目标映射 PSS / RSS KiB | 目标映射 Private Dirty / 代码 RSS KiB | 整个探针 PSS / Private Dirty KiB |
|---|---:|---|---|---|---:|---:|---:|---:|
| geocoding | 3 | 14243.740 / 14142.630 / 14217.667；**14217.667** | 14272 / 14094 / 14246；**14246** | 1543 / 0 | 3 | 4576 / 4576 | 1524 / 8 | 8130 / 3320 |
| LWE common-impl 1.6.0 | 3 | 177107.778 / 177458.426 / 178091.796；**177458.426** | 175481 / 175916 / 176536；**175916** | 3888 / 0 | 3 | 4036 / 4036 | 672 / 1856 | 12727 / 3240 |

两目标的内存试验 SwapPss 都为 0。LWE 内存试验第三次加载用时 240434 µs，是不同采集流程的一次波动，**未纳入性能中位数**。LWE 独立 `loader_smoke` 还完成每进程连续三次加载/卸载、缺符号及缺库错误路径；三进程均退出 0，但真实 UI、JS、渲染、网络和媒体业务入口未得到核实。geocoding 探针检查其已有析构符号、映射和加载，**未执行号码解析/地理编码功能 oracle**。因此两组件的完整 FUNCTIONAL 均为 `NOT_TESTED`，不能因 dlopen 成功标记业务 PASS。

nsjail 独立 `--help` 三次均退出 0，进程 real time 为 0.132/0.039/0.039 s；第一次有 31 次 major fault，其后两次为 0，故不把首次加载称为可比热缓存。一个受 10 秒外层和 5 秒 nsjail 限时的非 root 正例以 `-Mo --chroot / --disable_proc -- /bin/echo BASELINE_NJ_OK` 退出 0，日志显示 namespace 参数及 `PIDs left: 0`。它仅证明该正例可运行，seccomp/cgroup/Smack 负例、安全回归和实际业务安全门禁均 `NOT_TESTED`。nsjail 没有常驻映射内存基线，后续需相同短进程场景比较缺页和加载行为。

## RELRO 相关映射口径

`relro_overlap.py` 将 PT_GNU_RELRO 的**文件偏移页区间**与对应文件的非执行只读 VMA 交叉；该 VMA 的 RSS/PSS/Private Dirty 是上界代理值，VMA 可延伸至 RELRO 区间外，不能称为精确 RELRO 物理页或全部 COW 成本。每轮三进程合计：CoreCLR 重叠 VMA PSS 246、Private Dirty 84 KiB；CLR JIT 21、0 KiB。独立内存探针每次：geocoding 重叠 VMA PSS/Private Dirty 均 1524 KiB；LWE common-impl 均 672 KiB。数据见 `relro-overlap-vmas.csv`。不从这些数字推导 RELR/ICF 节省量。

## 后续 A/B 冻结与阻塞项

- 同一 `.25` 设备、同一 headed ARMv7l 配方、loader/libc/ELF 身份检查、相同绝对库路径及探针哈希；每次刷机后重新确认 image build ID/哈希、boot ID、内核页及设备空闲。Guarded RELR、Safe ICF 的应用镜像分别按已匹配静态清单核实。性能与内存分别跑；先执行短 loader/功能门禁，候选加载失败立即停止。
- RELR 重点：geocoding/LWE 独立加载 CPU、时延、fault、目标库 PSS/RSS；CoreCLR/CLR JIT Idle 映射。ICF 重点：CoreCLR/CLR JIT 代码 RSS、`.data.rel.ro` 相关 VMA，加载业务场景。系统 cohort PSS、Private Dirty、SwapPss、MemAvailable 只作辅助；不可由三次 Baseline 推出收益或统计显著性。
- **BLOCKED / NOT_TESTED**：geocoding 真正号码解析/地理编码 oracle、LWE UI/JS/渲染/网络/媒体业务入口、nsjail seccomp/cgroup/Smack 全面正负例、系统启动时间、长稳及候选 A/B。需要组件 owner 提供可固定的业务入口和正确性预期；没有这些门禁不得宣称产品级 No-Regression。
- 完成检查时仍为 UID 5001、同一 boot ID，没有本轮探针或 nsjail 子进程残留。设备私有测试目录保留供同条件 Candidate 测试；没有继续设备操作。

## 下一张镜像与交付

**请用户手动刷入 Guarded RELR**：本地准确路径 `/home/linhao/lss/LLD_Optimization/experiments/guarded_relr_image_validation/1245047/downloads/tizen-unified-toolchain_20261201.090353_tizen-headed-armv7l.tar.gz`，SHA-256 `834bfeea2ba42f26e15bd573282b0861dce05a77c804dd91f6c0397f3bb968a6`（此前官方 checksum 与本地归档已在匹配镜像静态验收中核实；本轮复用该归档）。由用户完成刷机后，再另行开始 Candidate 设备验证。本轮到此停止设备操作。

公开的精选证据为 `idle-summary.csv`、`target-idle-mappings.csv`、`geocoding-performance.csv`、`geocoding-memory.csv`、`lwe-performance.csv`、`lwe-memory.csv`、`lwe-loader.csv`、`nsjail-help.csv`、`relro-overlap-vmas.csv`、两组 `aggregate.json`/`capture-manifest.json`/`restore.json`、`trial-summary.json` 及 `raw-evidence-sha256.json`。完整原始 smaps、进程表和探针日志仅在 workspace 留存，未推送。
