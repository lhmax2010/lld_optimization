# 接显示器后的 QB 1247737 Baseline 复测

**结论：需要并已完成受影响项目的复测。**用户确认首次 Baseline 采集时 RPi4 未接显示器；首次报告没有 DRM connector 状态，不能用于接显示器后的 headed 镜像 A/B。随后在专用 `.25` 上重新核实相同镜像和 boot ID、HDMI-A-1 `connected` 且 `enabled`，fb0 virtual size `3840×2160`，完成三轮 Idle 和分开的加载/内存采样。实际画面内容与业务 UI 渲染仍未验证。两组间的差异包含时间、缓存和后台状态变化，**不能归因于显示器本身或 LLD 优化**。

## 身份及执行约束

| 项目 | 复测证据 |
|---|---|
| 设备 | 仅 `192.168.108.25:26101`；未访问 `.13` |
| 镜像 | `tizen-unified-toolchain_20261203.094314`，与首次 Baseline 相同 |
| boot ID | `43991648-4db9-43e0-ba71-6c509708917e`，与首次相同 |
| loader/libc | `check_identity.py --compare` 前后均 PASS，身份哈希与首次相同 |
| 显示状态 | `/sys/class/drm/card0-HDMI-A-1/status=connected`，`enabled=enabled`，`/sys/class/graphics/fb0/virtual_size=3840,2160` |
| 权限及清理 | 初始和最终 UID 5001；只读 G0 临时 SDB root 后 `root off` 返回 0；最终无探针/nsjail 子进程 |

`display-preflight.local.txt`、`display-state.local.txt`、`identity-before.json`、`identity-after.json` 和 `postcheck.local.txt` 留在 workspace，原始证据 SHA-256 见 `raw-evidence-sha256.json`。不公布完整进程表及 smaps。

## 稳定 Idle，三轮原始汇总

沿用同一 G0 采集器、三次空闲准入和稳定 cohort 聚合。每轮采集约 16.0、16.1、22.9 秒；`/proc` 读取非原子，分析器排除了身份/映射不稳的项。所有值单位为 KiB，稳定 cohort 有 49 个用户进程。`cohort PSS` 是可读取且稳定的用户进程 PSS 求和，不代表全部内核/GPU 内存。Shared Clean 与代码 RSS 是 VMA 观测总和，不能再按物理页求和。

| 轮次 | cohort PSS | Private Dirty | Shared Clean | 代码 RSS | SwapPss | MemAvailable |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 214647 | 172348 | 155652 | 150076 | 704 | 7084536 |
| 2 | 214861 | 172564 | 155652 | 150076 | 704 | 7081608 |
| 3 | 215165 | 172868 | 155652 | 150076 | 704 | 7077356 |

| 实际映射 ELF | 进程数 | PSS | RSS | Private Dirty | Shared Clean | 代码 RSS | SwapPss |
|---|---:|---:|---:|---:|---:|---:|---:|
| CoreCLR | 3 | 1184 | 1852 | 84 | 520 | 1124 | 0 |
| CLR JIT | 3 | 1214 | 1416 | 0 | 224 | 1240 | 0 |
| enlightenment | 1 | 984 | 988 | 28 | 8 | 600 | 0 |
| homescreen libapp.so | 1 | 5040 | 5040 | 4 | 0 | 2832 | 0 |
| homescreen libflutter_engine.so | 1 | 2708 | 2708 | 208 | 0 | 2500 | 0 |

geocoding、LWE common-impl 和 nsjail 均未出现在 Idle 映射中；它们仍以独立加载/业务场景测试。逐轮值见 `idle-summary.csv`，文件映射汇总见 `target-idle-mappings.csv`。

## 独立加载及内存复测

使用与首次相同的绝对库路径、`pilot_probe` 二进制哈希、三次独立新进程、15 秒子进程监督和外层 25 秒超时。每次命令先核实 UID、镜像、HDMI `connected`、探针与目标 ELF 哈希；12 次均退出 0、子进程已回收，目标文件页在计时前全部通过 `mincore` 驻留检查。仅目标文件缓存状态明确，依赖缓存不能保证完全相同。性能与 smaps 采集在不同试验中进行；内存试验的加载时间不作为性能结论。

| 目标 | 性能 `dlopen` µs，三轮 | CPU user+system µs，三轮 | Minor / Major fault，各轮 | 内存试验 n | 目标映射 PSS / RSS | 目标 Private Dirty / 代码 RSS | 整进程 PSS 中位数 |
|---|---|---|---|---:|---:|---:|---:|
| geocoding | 15013.981 / 15265.407 / 14657.870 | 15047 / 15292 / 14687 | 1543 / 0 | 3 | 4576 / 4576 | 1524 / 8 | 8107 |
| LWE common-impl 1.6.0 | 176631.741 / 177040.574 / 178196.185 | 174008 / 175434 / 176532 | 3888 / 0 | 3 | 4036 / 4036 | 672 / 1856 | 12148 |

目标库 PSS 和 Private Dirty 在两种显示条件下均相同；探针进程总体 PSS 有变化，因此后续仍需固定显示和背景条件。两目标内存试验 SwapPss 均为 0。CoreCLR/CLR JIT 的 RELRO 文件偏移交叠 VMA 指标与首次相同：每轮 CoreCLR PSS 246、Private Dirty 84 KiB；CLR JIT PSS 21、Private Dirty 0 KiB。它们只是整个 VMA 的代理上界，非精确 RELRO 物理页；见 `relro-overlap-vmas.csv`。

nsjail `--help` 再次退出 0，基础 namespace 正例再次输出 `BASELINE_NJ_OK`、退出 0 且日志 `PIDs left: 0`。此复测仍**未验证** seccomp、cgroup、Smack 全面正负例。geocoding 号码解析/地理编码和 LWE UI/JS/渲染/网络/媒体功能入口仍未核实，业务功能均为 `NOT_TESTED`。显示器连接与 `enabled` 不等于图形业务功能 PASS。

## 两次条件的描述性对照

| 指标（中位数） | 未接显示器（首次） | 接显示器（本次） | 观察差值 |
|---|---:|---:|---:|
| 稳定 cohort PSS KiB | 206318 | 214861 | +8543 |
| 稳定 cohort Private Dirty KiB | 171396 | 172564 | +1168 |
| 稳定 cohort 代码 RSS KiB | 141080 | 150076 | +8996 |
| MemAvailable KiB | 7491844 | 7081608 | −410236 |
| CoreCLR 映射 PSS KiB | 428 | 1184 | +756 |
| CLR JIT 映射 PSS KiB | 90 | 1214 | +1124 |
| geocoding `dlopen` µs | 14217.667 | 15013.981 | +796.314 |
| LWE `dlopen` µs | 177458.426 | 177040.574 | −417.852 |

这些差值是**不同时间的两个 Baseline 状态**，不是受控“插拔显示器”因果实验，也不是 RELR/ICF 效果。尤其 MemAvailable 包含进程 PSS 之外的文件缓存、内核/GPU 等因素；不能将 410236 KiB 全部归为显示输出成本。三次小样本加载时延差异不可作显著性或无回退声明。

## 后续 Candidate 的匹配条件

正式 RELR/ICF 真机 A/B 应使用本次**接显示器**的 Baseline，并在候选镜像上再次确认 HDMI `connected/enabled`、相同可见分辨率/虚拟尺寸、镜像/loader/libc/目标 ELF 身份、空闲准入、探针哈希、次数和超时。若显示状态或业务入口不一致，相关 A/B 指标判 `INCONCLUSIVE`。本次仅重测 Baseline，没有刷机或测试 Candidate，也没有产品级 No-Regression PASS。
