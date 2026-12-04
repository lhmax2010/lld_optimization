# A3：Safe ICF 回滚复测与镜像真机探索阶段结论

**结果：A3 回滚后，LWE common-impl 的目标映射 PSS/RSS、代码映射 PSS/RSS 和 Private Dirty 在三次独立采样中全部恢复到 A1/A2 Baseline 的 4036/4036、1856/1856、672 KiB。** 这加强了 Safe ICF 的局部内存下降证据；整机内存、完整功能与安全无回退仍未通过产品验收。设备操作已结束。本轮只访问 `192.168.108.25:26101`，没有访问 .13、刷机或修改系统库与设置。

## 回滚身份与设备退出检查

设备为 headed ARMv7l QB 1247737，snapshot `20261203.094314`，boot ID `c6597071-4fc0-435e-96ac-4be533c325ea`，内核 `6.12.80-arm-rpi4-v7l`，页大小 4096 B。loader、libc、LWE common-impl、CoreCLR、CLR JIT 的实机 SHA-256 分别为：

| ELF | A3 SHA-256 | 与 A2 |
|---|---|---|
| `/usr/lib/ld-linux.so.3` | `d7039e125c02fc92c2432474ff50c9f5eb487be08bda8013035677b8803bfe63` | 相同 |
| `/usr/lib/libc.so.6` | `c81b7a9460550c3715e6ffdfd490b1afdb43fa7a4a12244fd1c9833c00d9fe97` | 相同 |
| LWE common-impl 1.6.0 | `82fc3cd6ba1f7b2dbf40b35fba072b61a4a6734039dc1f663ae5fd5121aec391` | 相同 |
| `libcoreclr.so` | `2ccfe0b365c1a703bc03e91a823215ede939baaa0d80274a0c8ffccb28618c0c` | 相同 |
| `libclrjit.so` | `9f01cd9578c0e4ac3d44565eb06ae3328d749255b5c78e88ec6b4bf7635d6f65` | 相同 |

HDMI-A-1 为 `connected/enabled`，EDID SHA-256 `a00f89e53ce058b857a4e6f693de191513ae83617750deadfd6d0da894197f1c`；活动 DRM pixelvalve-2 模式为 **4096×2160 @ 30 Hz**，fb0 virtual size `4096,2160`。enlightenment 和 homescreen 进程存在；画面像素是否完全一致仍为 UNKNOWN。安全服务 `privilege-checker-integrity.service` 在本次 Baseline boot 中 `inactive (dead)`、ExecStart `status=0/SUCCESS`；这只是状态记录，不继续调查其启动机制。Safe ICF 开测时该服务已失败，先前 Baseline 准备 boot 也曾失败，因此镜像间安全因果仍 UNKNOWN。

所有探针前后 SDB 均为 UID 5001；为读取 DRM state 曾短暂使用现有 SDB root 调试能力，随即执行 `root off` 并核实 UID 5001。三个探针均退出 0，监督器记录 `reaped=true`、`pid_absent=true`，无超时。结束时同一 boot、HDMI 和 framebuffer，未发现 `pilot_probe`/`loader_smoke` 进程残留。本轮上传到 owner 私有目录的固定哈希探针已清理，最终 SDB UID 5001。原始命令与哈希索引见 `preflight.local.txt`、`drm-and-root-restore.local.txt`、`postcheck.local.txt`、`cleanup.local.txt` 和 `EVIDENCE_INDEX.json`。

## A3 LWE 三次独立内存复测

沿用 A2 的同一个 `pilot_probe` 二进制，SHA-256 `0de539f0d07a32c57dd6956fb4c71547dc1ca1499e268271baddad69f74be6d1`，相同 LWE preload/target 路径、owner 私有目录、15 秒子进程 deadline/2 秒终止升级、256 MiB 地址空间和外层 25 秒 timeout。`run_a3.py` 从 A2 固定脚本缩减为**仅三次 LWE `memory` 模式**，并将 boot ID 更新为 A3；没有运行性能模式、geocoding 或 G0。每轮验证目标文件页在加载前驻留、目标与 preload 的实际映射、maps/smaps 一致性及安全退出。内存采样与性能测量分开；本次内存探针包含的计时字段不用于性能结论。

| 指标，KiB | A1 Baseline | RELR | A2 Baseline | Safe ICF | A3 Baseline |
|---|---:|---:|---:|---:|---:|
| LWE 目标映射 PSS/RSS | 4036/4036 | 2904/2904 | 4036/4036 | 3932/3932 | **4036/4036** |
| LWE 代码映射 PSS/RSS | 1856/1856 | 1932/1932 | 1856/1856 | 1804/1804 | **1856/1856** |
| LWE 目标 Private Dirty | 672 | 672 | 672 | 656 | **672** |
| LWE 目标 SwapPss | 0 | 0 | 0 | 0 | 0 |

每一阶段各 3 次独立内存进程，上表每项的 3 次原始读数完全相同；逐项原值、范围及原始文件见 `lwe-five-phase-summary.csv` 和 `lwe-memory.csv`。A3 对比 Safe ICF 回升目标 PSS **104 KiB**、代码 PSS **52 KiB**、Private Dirty **16 KiB**，均恰好返回 A2。以 A2 为参照，ICF 的探索性局部下降分别为 **2.58%**、**2.80%**、**2.38%**。Private Dirty 的 16 KiB 与原 ICF RELRO 重叠 VMA 代理差值重合，不可再次相加。A3 不提供独立的完整业务、异常展开或性能复测。

RELR 的 LWE 目标映射 PSS 相对 Baseline 为 **−1132 KiB（−28.05%）**，Private Dirty 不变；RELR 的代码映射 PSS 却是 **+76 KiB**，不能把目标映射下降解释为代码驻留改善。先前 geocoding 的目标 PSS 为 Baseline 4576→RELR 1600 KiB，Private Dirty 1524 KiB 不变；本轮未重测。两项局部数据来自既有 A1/RELR/A2 证据。

## 整机观察与兼容性

`system-five-phase.csv` 只汇集已有稳定 Idle cohort：A1、RELR、A2、Safe ICF 的 PSS 中位数依次为 **214861 / 213811 / 212029 / 212057 KiB**。A3 根据任务边界没有采集 Idle，故为 `NOT_MEASURED`。A1→A2 两次 Baseline 自身变化 **−2832 KiB**，大于 A1→RELR 的 **−1050 KiB**；A2→ICF 仅 **+28 KiB**。Private Dirty 与 MemAvailable 的方向也不支持可归因的整机收益。CoreCLR/JIT 的 Idle 代码驻留跨 boot 明显漂移，且 A3 没有重复全系统采集。**System PSS、Private Dirty 和 MemAvailable 的镜像级效果均为 INCONCLUSIVE。**

已完成的有限加载检查：RELR LWE/geocoding、Safe ICF LWE 的 loader smoke 通过；nsjail 基础 namespace 正例通过。RELR boot 的权限完整性服务失败，Safe ICF 开测也失败；Baseline A2 和 A3 成功，但先前 Baseline 准备 boot 失败。这些现象不能支持 RELR 或 ICF 的安全无回退结论。LWE UI/JS/渲染/网络/媒体、CoreCLR/JIT 业务、nsjail seccomp/cgroup/Smack 正负例、EHABI 异常展开及长期稳定性均未完成对等真机验证。启动、加载时延的小样本先前观测也不足以作性能非劣效判定。

| 门禁 | RELR | Safe ICF |
|---|---|---|
| 匹配目标 ELF 的局部映射内存趋势 | 观察到下降，A1/A2/A3 Baseline 恢复 | 观察到下降，A3 回滚恢复 |
| 整机内存与性能 | INCONCLUSIVE | INCONCLUSIVE |
| 有限 loader/nsjail 测试 | PASS（仅已测入口） | PASS（仅已测入口） |
| 完整业务、EHABI、完整安全测试 | NOT_TESTED / BLOCKED | NOT_TESTED / BLOCKED |
| privilege-checker-integrity 安全差异 | UNKNOWN；安全验收 BLOCKED | UNKNOWN；安全验收 BLOCKED |
| 产品级 No-Regression / 推广 | BLOCKED | BLOCKED |

**阶段性研发结论：**保留 RELR 与 Safe ICF 的候选和可回滚实验资料。RELR 在 geocoding/LWE 的文件映射 PSS 上有较大、重复出现的局部收益；Safe ICF 在 LWE 上有较小但 A2→ICF→A3 可逆的局部收益。现有系统级 A/B、显示/UI 完全一致性、完整业务和安全服务状态不足以支持产品推广。下一阶段由组件 owner 核实权限完整性服务跨 boot 失败的原因，固定同一业务/UI 工作负载和镜像输入，完成完整功能、安全与长期稳定性门禁，并在相同场景测实际代码驻留及目标映射；不为追求整机 PSS 显著性无限增加采样。此阶段真机镜像探索已结束，设备保持用户手动刷入的 Baseline 1247737。

## 证据索引

本目录 `EVIDENCE_INDEX.json` 给出 A3 原始 smaps/命令文件、固定脚本、派生 CSV 及既有四阶段报告的 SHA-256；原始 `.local.txt` 仅留在本 workspace，GitHub 提交精选报告、脚本、CSV、摘要和哈希，不提交整份 `/proc` 原文。A1、RELR、A2、Safe ICF 的原始读数和限制分别见相邻 `device_baseline/display_connected_recheck/`、`device_relr_1245047/retest_01/`、`device_baseline_a2/`、`device_icf_1246356/exploratory_01/` 报告。本轮不修改这些既有证据。
