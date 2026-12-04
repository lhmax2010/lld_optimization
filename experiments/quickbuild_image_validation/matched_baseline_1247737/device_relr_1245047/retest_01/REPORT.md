# Guarded RELR 1245047：`.25` 真机有界复测

**结果：本次设备连接、显示状态及测试进程清理核验通过；目标库局部 RELR 效果再次观察到；整机内存、安全和产品级 No-Regression 仍为 INCONCLUSIVE/BLOCKED。**本目录独立保留复测证据，不覆盖[上一轮受中断的报告](../REPORT.md)。正式对照只使用[接显示器的 QB 1247737 Baseline](../../device_baseline/display_connected_recheck/REPORT.md)，从未使用未接显示器的数据。本轮仅操作 `192.168.108.25:26101`。

## 准入、身份和异常状态

- 候选镜像为 headed ARMv7l `tizen-unified-toolchain_20261201.090353`，内核 `6.12.80-arm-rpi4-v7l`，页 4096 B。loader/libc、geocoding、LWE common-impl、CoreCLR、CLR JIT 和 nsjail 的实际 SHA-256 与此前 1245047 设备 ELF 记录一致；此前从设备拉取的四个 RELR ELF 已核实 DT_RELR/DT_RELRSZ/DT_RELRENT 和 `GLIBC_ABI_DT_RELR`。本次没有重新下载镜像或修改这些文件。
- 开始前连续三次、每次探针前后、结束时核验同一 boot ID `407f250e-39c5-45c3-b249-b9e365753a56`、同一硬件身份摘要、UID 5001、HDMI-A-1 `connected/enabled`、fb0 virtual size `3840×2160`。上一轮断线时短暂读到的另一 boot ID 本轮未复现；其来源仍 **UNKNOWN**。Baseline 没有记录刷新率和实际 UI 帧内容，故这两项严格等价性仍 **UNKNOWN**。
- **开测前** `privilege-checker-integrity.service` 已处于 failed。只读启动日志显示在 1970 时钟阶段恢复 `/opt/dbspace/.policy.db` 失败；该错误早于本轮任何探针。Baseline 没有此服务的状态或日志，不能判定它是 RELR 引入还是设备持久数据问题。未修改安全配置或数据库，安全 No-Regression **BLOCKED**。本轮结束时该服务仍 failed；测试窗口的 warning 日志没有新增 loader、OOM 或崩溃条目，但这不等于完整功能正常。
- 设备私有 probe 哈希与接显示器 Baseline 相同：`pilot_probe` 为 `0de539f0d07a32c57dd6956fb4c71547dc1ca1499e268271baddad69f74be6d1`。G0 采集器及解析器逐字节与 Baseline 一致，三次空闲准入间隔 5 秒、快照之间间隔 8 秒。`run_retest.py` 使用同一目标、参数和超时；只在计时子进程外增加 boot/硬件/HDMI 身份检查，防止上一轮连接切换问题再次污染结果。具体见 `method-identity.json`。

## G0 三轮：保留无效组，使用一次补采组

首次复测的三轮原始快照完整保存于 `g0/`，但第 2 轮 homescreen `runner` 的 `/proc/maps` 与随后读取的 `/proc/smaps` 中 `/dev/dri/renderD128` VMA 发生漂移。分析器按非原子快照规则剔除该进程，使“三轮稳定 cohort”只有 48 个，PSS 约 156 MiB。**这是采集口径缺口，不是 homescreen 退出或系统内存下降。**该组不得用于 A/B 计算，也未删除其原始数据。

随后仅补做一组完全相同的三轮，保存于 `g0_repeat/`：homescreen `runner` 在三轮均以相同 PID/starttime 被有效读取；稳定 cohort 为 49 个。与 Baseline 按 exe/name/UID 的多重集合比较，48 种进程身份、49 个进程完全对应，新增或缺失均为 0。两组快照各约 15–16 秒，仍是非原子采集；真实业务热度、GPU 和缓存状态不能仅由进程身份保证相同。

| Idle 指标（KiB，稳定用户进程 cohort） | Baseline 三轮 | RELR 有效三轮 | 中位数差值 | 变化率 |
|---|---|---|---:|---:|
| PSS | 214647 / 214861 / 215165 | 213631 / 213811 / 214111 | −1050 | −0.489% |
| Private Dirty | 172348 / 172564 / 172868 | 173996 / 174176 / 174476 | +1612 | +0.934% |
| Shared Clean（VMA 观测求和） | 155652 / 155652 / 155652 | 153232 / 153232 / 153232 | −2420 | −1.555% |
| 代码 RSS（VMA 观测求和） | 150076 / 150076 / 150076 | 148200 / 148200 / 148200 | −1876 | −1.250% |
| SwapPss | 704 / 704 / 704 | 724 / 724 / 724 | +20 | +2.841% |
| MemAvailable | 7084536 / 7081608 / 7077356 | 6878928 / 6888500 / 6817332 | −202680 | −2.862% |

`cohort PSS` 是身份稳定且可读取的用户进程 PSS 之和，不包括内核/GPU；Shared Clean 和代码 RSS 不能再当作去重物理页求和。PSS 下降同时伴随 Private Dirty 上升和 MemAvailable 下降，因此**不能宣布系统内存改善**。

CoreCLR 和 CLR JIT 均实际被 3 个进程映射。CoreCLR PSS/RSS/代码 RSS 从 1184/1852/1124 变为 335/828/228 KiB；CLR JIT 从 1214/1416/1240 变为 111/348/264 KiB。两库 `.text` 静态大小在配对镜像中相同，代码驻留下降幅度远大于其 RELR 元数据变化，**不得将这两个 ELF 的全部 PSS 差值归因于 RELR**。映射差异 TOP30 与逐轮数据见 `idle-mapping-top30.csv`、`ab-comparison.csv`。

## 独立加载与内存：三次目标文件热缓存试验

每轮独立 owner 进程，探针在计时前确认目标文件页全部 `mincore` 驻留；依赖文件的缓存状态未被完整控制。性能计时与 smaps 内存采样分开。12 次探针及 LWE loader smoke 均退出 0、子进程 reaped/pid_absent；所有三次计时样本的 major fault 为 0。首次候选镜像测试曾有一次 LWE 冷依赖样本（91 major faults），本次没有复现；两份原始记录均保留。

| 指标 | Baseline 三轮 | RELR 复测三轮 | 中位数差值 | 变化率 |
|---|---|---|---:|---:|
| geocoding `dlopen`，µs | 15013.981 / 15265.407 / 14657.870 | 10220.871 / 11074.370 / 10344.945 | −4669.036 | −31.098% |
| geocoding loader CPU，µs | 15047 / 15292 / 14687 | 10248 / 11051 / 10316 | −4731 | −31.441% |
| geocoding minor faults | 1543 / 1543 / 1543 | 799 / 799 / 799 | −744 | −48.218% |
| geocoding 目标库映射 PSS/RSS，KiB | 4576 / 4576（各轮） | 1600 / 1600（各轮） | −2976 | −65.035% |
| geocoding 目标库 Private Dirty，KiB | 1524（各轮） | 1524（各轮） | 0 | 0% |
| LWE `dlopen`，µs | 176631.741 / 177040.574 / 178196.185 | 171445.574 / 172392.759 / 173378.574 | −4647.815 | −2.625% |
| LWE loader CPU，µs | 174008 / 175434 / 176532 | 169792 / 170587 / 171684 | −4847 | −2.763% |
| LWE minor faults | 3888 / 3888 / 3888 | 3563 / 3563 / 3563 | −325 | −8.359% |
| LWE 目标库映射 PSS/RSS，KiB | 4036 / 4036（各轮） | 2904 / 2904（各轮） | −1132 | −28.048% |
| LWE 目标库 Private Dirty，KiB | 672（各轮） | 672（各轮） | 0 | 0% |

这两项**目标文件映射** PSS 下降与 RELR 静态压缩方向一致，且在前一次 Candidate 试验中也观察到同样数值，是局部实测证据。geocoding/LWE 包源码版本与主要代码/只读节大小在静态配对中一致，但 Base 构建环境有已登记漂移，目标页驻留也依赖进程状态，因此仍不称为严格单变量因果证明。整个探针进程 PSS 分别为 geocoding 8107→5121 KiB（中位数）、LWE 12148→11250 KiB；LWE 整进程 Private Dirty 3240→3260 KiB，目标库自身仍为 672 KiB。不能把整进程变化全部归给目标库。RELRO 重叠 VMA 指标只是页面上界代理，不等于精确 COW 成本。

## 功能、安全、稳定性与结论

- geocoding 加载和已有符号检查成功；号码解析/地理编码业务 oracle **NOT_TESTED**。LWE `loader_smoke` 三轮 dlopen/dlclose 与缺库/缺符号错误路径通过；UI、JS、渲染、网络、媒体业务 **NOT_TESTED**。
- nsjail ELF 在两镜像 SHA 相同且未启用 RELR。`--help` 和受 10 秒外层、5 秒 nsjail 限时的基础 namespace 正例返回 0，输出 `BASELINE_NJ_OK`、`PIDs left: 0`。seccomp、cgroup、Smack 正负例 **NOT_TESTED**。启动时已失败的权限数据库服务使系统安全 No-Regression **BLOCKED**。
- 本轮未见新的 loader 错误、探针崩溃、OOM 或测试窗口 journal warning；此前已存在的 boot warning 与 failed service 不能忽略。最后只读核验同一 boot/硬件、HDMI `connected/enabled`、UID 5001、无本轮测试进程；G0 两次均执行 `root off`。没有刷机、重启、替换库、修改 governor、drop_caches 或安全策略。

| 判定项 | 状态 |
|---|---|
| DEVICE_IDENTITY / DISPLAY_START_END | PASS（刷新率和 UI 帧状态 UNKNOWN） |
| RELR_ELF / LOADER_SMOKE | PASS（所测 ELF 和有限加载） |
| LOCAL_TARGET_MAPPING_PSS | PASS（局部观测，非系统收益） |
| WARM_LOAD_PERFORMANCE | INCONCLUSIVE（观察到改善，n=3，无正式统计门槛） |
| SYSTEM_PSS / PRIVATE_DIRTY / MEMAVAILABLE | INCONCLUSIVE（方向不一致，页面驻留与设备状态混杂） |
| FULL_FUNCTIONAL / NSJAIL_SECURITY | NOT_TESTED |
| SECURITY_NO_REGRESSION | BLOCKED（权限数据库服务失败，Baseline 状态缺失） |
| FORMAL_NO_REGRESSION / PRODUCT_ROLLOUT | BLOCKED |

**下一步：**由用户手动刷回 QB 1247737 Baseline，在相同显示器和业务条件下优先只读核实 `privilege-checker-integrity.service` 是否也失败，并记录硬件身份、刷新率和 UI 场景。只有排除连接/安全服务的差异，再开展正式整机 A/B。Codex 已停止本轮设备操作，不自动刷机。原始 `/proc`、探针、日志保留 workspace；GitHub 仅提交派生 CSV/JSON、脚本和原始 SHA-256 manifest。
