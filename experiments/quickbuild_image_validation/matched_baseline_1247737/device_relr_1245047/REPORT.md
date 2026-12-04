# Guarded RELR 1245047 真机 A/B：受中断的探索性结果

**结论：受影响目标库的实际映射与加载数据已取得；整机 A/B 和产品级无回退验收 BLOCKED。**设备 `.25` 在全部有界探针完成后发生 SDB 断线；一次重连后发现 boot ID 改变、HDMI 从 `connected/enabled` 变为 `disconnected/disabled`，并看到 `privilege-checker-integrity.service` 为 failed。发生原因与时间点不能完全确定，不能认定是 RELR 所致，也不能把测试前测得的系统 PSS 差值直接宣布为镜像优化收益。发现后停止了全部设备操作。本轮**只**使用 [接显示器的 QB 1247737 Baseline](../device_baseline/display_connected_recheck/REPORT.md)，未混用未接显示器数据。

## 设备和 ELF 准入

仅访问 `192.168.108.25:26101`，没有连接 `.13`。开始时为 `tizen-unified-toolchain_20261201.090353`、headed ARMv7l、内核 `6.12.80-arm-rpi4-v7l`、页大小 4096 B、UID 5001、boot ID `407f250e-39c5-45c3-b249-b9e365753a56`。HDMI-A-1 `connected/enabled`，fb0 virtual size `3840×2160`，与 Baseline 记录相同。**刷新率 Baseline 未记录，故不能证明刷新率完全相同；实际画面/UI 业务状态也没有功能 oracle。**

loader `/usr/lib/ld-linux.so.3` SHA-256 `d7039e125c02fc92c2432474ff50c9f5eb487be08bda8013035677b8803bfe63`、libc `/usr/lib/libc.so.6` SHA-256 `c81b7a9460550c3715e6ffdfd490b1afdb43fa7a4a12244fd1c9833c00d9fe97`，与 Baseline 相同。设备上 geocoding、LWE common-impl、CoreCLR、CLR JIT 四个 ELF 的 SHA-256 均与 1245047 Candidate inventory 精确一致；从**设备实际拉取**的四个 ELF 经 `readelf -d` 确认 DT_RELR、DT_RELRSZ、DT_RELRENT，并经 `readelf --version-info` 确认 `GLIBC_ABI_DT_RELR` 需求。nsjail 的 SHA 与 Baseline 相同且本镜像未启用 RELR；不能把 nsjail 正例当作 RELR 功能验证。逐文件哈希、标签、解码目标数见 `device-elf-identity.json`。这证明上述四个实际文件包含 RELR，并不能代替全镜像运行正确性证明。

刷机清除了私有测试目录；确认原目录空间/权限后，仅在 `/opt/usr/home/owner/media/lld-baseline-1247737-2c` 重建 mode 700 测试目录，上传与 Baseline 哈希完全相同的 `pilot_probe` 与 `loader_smoke`。没有写入系统库、loader、配置或安全策略。G0 `capture.py`/`analyze.py` 与 Baseline 逐字节相同；加载 runner 仅改目标镜像 ID 和两个目标 ELF 预期哈希，完整修改见 `runner-diff.patch`。探针路径、参数、三次重复、外层 25 秒超时和内存/性能分离均相同。附加第四个 LWE 性能试验的原因见下文。

## Idle 三轮及进程 cohort

三次空闲准入 load1 为 0.10/0.09/0.08，runnable 均为 1；没有识别到其他实验进程。三次只读 `/proc` 快照各约 16–17 秒，SDB root 采集结束后 `root off` 返回 0、UID 5001。两边每轮稳定 cohort 均为 49 个进程；按 exe/name/uid 多重集合逐项匹配，48 种身份、无新增或缺失身份。**进程身份匹配并不保证相同代码热度、GPU 状态或刷新率。**

| 指标，KiB（稳定 cohort，除特别注明） | Baseline 三轮 | RELR 三轮 | 中位数差值 | 变化率 |
|---|---|---|---:|---:|
| PSS | 214647 / 214861 / 215165 | 211573 / 211781 / 211017 | −3288 | −1.530% |
| Private Dirty | 172348 / 172564 / 172868 | 173436 / 173644 / 172880 | +872 | +0.505% |
| Shared Clean（VMA 求和） | 155652 / 155652 / 155652 | 149396 / 149396 / 149400 | −6256 | −4.019% |
| 代码 RSS（VMA 求和） | 150076 / 150076 / 150076 | 144924 / 144924 / 144928 | −5152 | −3.433% |
| SwapPss | 704 / 704 / 704 | 724 / 724 / 724 | +20 | +2.841% |
| MemAvailable | 7084536 / 7081608 / 7077356 | 6896832 / 6930320 / 6891288 | −184776 | −2.609% |

`cohort PSS` 是读取成功、身份稳定的用户进程 PSS 总和，不包含内核/GPU 内存。Shared Clean 和代码 RSS 是各 VMA 观测值相加，不能当作去重物理页。三轮非原子快照仅描述各自 Idle 状态。Candidate 的 MemAvailable **更低**，与 cohort PSS 下降方向相反；文件缓存、内核/GPU 与启动状态未得到等价证明。故系统内存结论 **INCONCLUSIVE**，不报告“系统 PSS 改善 1.53%”作为 RELR 收益。

| Idle 文件，三个实际映射进程的每轮合计中位数 | Baseline PSS / RSS / 代码 RSS | RELR PSS / RSS / 代码 RSS | Private Dirty B→C |
|---|---:|---:|---:|
| CoreCLR | 1184 / 1852 / 1124 | 335 / 828 / 228 | 84→76 KiB |
| CLR JIT | 1214 / 1416 / 1240 | 111 / 348 / 264 | 0→0 KiB |

CoreCLR/CLR JIT 的 `.text` 静态大小在配对镜像中不变，但本轮代码 RSS 大幅下降，故 **−849/−1103 KiB PSS 不能归为 RELR 重定位元数据收益**。`idle-mapping-top30.csv` 同时显示 Gallium 映射 PSS +1430 KiB、homescreen 与 enlightenment 等图形映射也变化，提示页面驻留/运行状态差异。文件映射和 cohort 逐项见 `ab-comparison.csv`、`cohort-identity-ab.csv`、`idle-mapping-top30.csv`。

## 独立加载与目标库内存

每轮新进程；计时前探针确认目标文件全部页面驻留，**没有**证明所有依赖都在热缓存。性能计时和 smaps 采集分别运行。三轮原始值、范围、差值与百分比均在 `ab-comparison.csv`；以下仅列关键值。退出码均为 0，子进程已回收，无探针报告的 loader error 或崩溃。

| 指标 | Baseline 三轮 | RELR 三轮 | 中位数差值 | 变化率 |
|---|---|---|---:|---:|
| geocoding `dlopen`，µs | 15013.981 / 15265.407 / 14657.870 | 17168.759 / 10194.648 / 10233.185 | −4780.796 | −31.842% |
| geocoding loader CPU，µs | 15047 / 15292 / 14687 | 17214 / 10223 / 10215 | −4824 | −32.060% |
| geocoding minor faults | 1543 / 1543 / 1543 | 799 / 799 / 799 | −744 | −48.218% |
| geocoding 目标库 PSS/RSS，KiB | 4576 / 4576（各轮） | 1600 / 1600（各轮） | −2976 | −65.035% |
| geocoding 目标库 Private Dirty，KiB | 1524（各轮） | 1524（各轮） | 0 | 0% |
| LWE 热缓存 `dlopen`，µs | 176631.741 / 177040.574 / 178196.185 | 176308.222 / 173329.037 / 173439.389 | −3601.185 | −2.034% |
| LWE 热缓存 loader CPU，µs | 174008 / 175434 / 176532 | 173750 / 171769 / 171666 | −3665 | −2.089% |
| LWE 热缓存 minor faults | 3888 / 3888 / 3888 | 3563 / 3563 / 3563 | −325 | −8.359% |
| LWE 目标库 PSS/RSS，KiB | 4036 / 4036（各轮） | 2904 / 2904（各轮） | −1132 | −28.048% |
| LWE 目标库 Private Dirty，KiB | 672（各轮） | 672（各轮） | 0 | 0% |

两目标热缓存有效样本均为 3 次且 major faults 为 0。**Candidate 首轮 LWE 另有 91 次 major fault、610703.703 µs**，虽然目标文件页已预热，依赖缓存明显未满足热缓存条件；该样本保存在 `lwe-performance-all.csv` 和原始日志，不进入热缓存三次中位数。仅补做一次同参数试验取得第三个 0-major-fault 样本，没有无限重复或丢弃异常记录。首次加载/冷依赖性能 **INCONCLUSIVE**，需在 Baseline 上做真正同条件冷启动比较。

geocoding 目标库映射 PSS/RSS −2976 KiB、LWE −1132 KiB，和两库 RELR 重定位表显著缩小的静态方向一致；这是**该探针独立进程内目标映射的实测差值**，可作为 RELR 的局部效果证据。不能外推为系统 PSS。geocoding 代码 RSS 8→12 KiB、LWE 1856→1932 KiB；Private Dirty 均不变。整探针 PSS 8107→5121 KiB（geocoding）和 12148→11332 KiB（LWE），后者还有其他依赖驻留变化，不能把整进程差值全部归给目标库。PT_GNU_RELRO 重叠 VMA 的 geocoding/LWE Private Dirty 亦保持 1524/672 KiB；该 VMA 指标只是 RELRO 成本的上界代理。

两镜像的这两个包源码版本相同，静态配对中 `.text`、`.rodata` 等主要节大小一致，动态重定位表按 RELR 预期变化；因此目标文件映射差值有较强的 RELR 解释力。不过 Base 构建环境存在已登记差异，且页面驻留受进程状态影响，**这仍不是严格单变量因果证明**。

## 功能、安全与中断

- LWE 既有 `loader_smoke` 在 Candidate 上连续三次 `dlopen/dlclose`，缺库/缺符号错误路径符合预期；geocoding 探针加载并检查已有符号。号码解析、地理编码、LWE UI/JS/渲染/网络/媒体实际业务 **NOT_TESTED**。
- nsjail 的 ELF SHA 与 Baseline 相同。`--help` 与 `-Mo --chroot / --disable_proc --time_limit 5 -- /bin/echo BASELINE_NJ_OK` 基础 namespace 正例均退出 0，`PIDs left: 0`。seccomp、cgroup、Smack 全面安全回归 **NOT_TESTED**。
- 在旧 boot 的 11:20–11:32 KST 测试窗口，root 只读 `journalctl -b -p warning` 查询返回 `No entries`；普通用户 journal 无读取权限。**这不是所有错误皆不存在的证明。**
- 随后 SDB 连接中断；一次只针对 `.25` 的重连发现新 boot ID `d1bc7999-a072-4ab0-8ec2-f1f973123038`、HDMI `disconnected/disabled`、fb0 virtual size `1024×768`，`systemctl --failed` 列出 `privilege-checker-integrity.service`。首次和 Candidate 测试前未记录该 service 的基线状态，不能判定其为新增回归；重启/断线原因 **UNKNOWN**。发现后立即停止设备操作。
- 旧 boot 的 G0 `root off` 成功且 UID 恢复 5001；所有探针日志均记录子进程 reaped/pid_absent。新 boot 的最后一次检查 UID 5001、未见探针/nsjail 子进程。新 boot 的无残留不证明重启前系统无其他异常。私有测试文件留在测试目录，没有改动生产库。

## 判定与下一步

| 验证项 | 状态 | 理由 |
|---|---|---|
| DEVICE_ELF_IDENTITY / DT_RELR | PASS | 实际设备哈希、拉取 ELF 的 dynamic tags/版本需求匹配 |
| LOADER_SMOKE | PASS（有限） | geocoding/LWE 有界加载成功；LWE 多轮加载与错误路径通过 |
| NSJAIL_BASIC | PASS（有限） | 基础 namespace 正例通过；此 nsjail 未启用 RELR |
| TARGET_MAPPING_PSS | PASS（局部观测） | 两库目标映射三次稳定下降，Private Dirty 不变 |
| WARM_LOAD_PERFORMANCE | INCONCLUSIVE | 有改善的探索性读数；n=3，首轮 LWE 冷依赖异常，无正式统计结论 |
| SYSTEM_MEMORY / SYSTEM_PSS | INCONCLUSIVE | UI/代码驻留差异、MemAvailable 反向变化，且随后重启/显示断开 |
| DISPLAY/REFRESH_EQUIVALENCE | INCONCLUSIVE | 起始 HDMI/虚拟尺寸匹配；Baseline 刷新率和实际 UI 状态无证据，最终状态改变 |
| FULL_FUNCTIONAL / SECURITY | NOT_TESTED | 缺业务与完整安全测试入口 |
| STABILITY / FORMAL_NO_REGRESSION | BLOCKED | 非预期重启、HDMI 断开、failed service 来源未查明 |

**建议先由用户检查 `.25` 的供电、显示器连接和重启原因；不要将本轮整机差值用于推广决策。**若要继续严格镜像 A/B，请用户手动刷回 QB 1247737 Baseline，固定同一显示模式/刷新率与 UI 场景，先复测启动状态和相同冷/热加载；同时核对 `privilege-checker-integrity.service` 是否在 Baseline 也失败。Codex 不执行刷机或再连接设备。全部原始证据保留 workspace，发布的 CSV/JSON 与原始 SHA-256 manifest 可复核本轮有限观察。
