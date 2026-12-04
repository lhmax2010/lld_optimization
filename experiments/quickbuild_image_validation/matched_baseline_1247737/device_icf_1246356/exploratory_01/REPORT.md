# Safe ICF 1246356：RPi4 .25 探索性真机验证

**结论：Safe ICF 镜像及三个目标 ELF 身份核验通过，LWE common-impl 在 3 次独立内存采样中均观察到局部映射内存下降；整机 PSS、性能、完整业务与安全无回退均未通过正式验收。**本轮仅操作 192.168.108.25:26101，未访问 .13，未刷机、重启或修改系统配置。用户已手动刷入 headed ARMv7l QB 1246356，snapshot 20261202.093331。正式 A/B 原本 BLOCKED，本报告只作有界探索，不宣称产品级 No-Regression PASS。

## 身份、显示、安全与退出检查

- 设备启动 ID 为 81316fe3-9e0f-496a-9cd3-9825f20b2499，内核 6.12.80-arm-rpi4-v7l，页大小 4096 B；设备 MAC 与先前 .25 相同，探针硬件身份守卫也通过。loader SHA-256 d7039e125c02fc92c2432474ff50c9f5eb487be08bda8013035677b8803bfe63，libc SHA-256 c81b7a9460550c3715e6ffdfd490b1afdb43fa7a4a12244fd1c9833c00d9fe97，与匹配 Baseline 相同。实际 CoreCLR、CLR JIT、LWE common-impl 哈希分别为 afc5303733ff7cd559509f029205f64682a546264c6043e09b789381139ba478、858c33b825d6f3113bcffc78752f4faef943ddf476ba50da9d40e230d1591ce5、71a689f40848f6a5d3d3c9f6ceee315e25d8a47a2ad392aca2aeaec6c9df9dce，与静态 Safe ICF 配对记录一致；nsjail 实机哈希为 ed870f7736ef96199f889cce485c2effd5d22206e8ed96a0e0b8b75669d8a694。
- HDMI-A-1 connected/enabled，EDID SHA-256 a00f89e53ce058b857a4e6f693de191513ae83617750deadfd6d0da894197f1c，与上一轮 Baseline 准备时相同。活动 pixelvalve-2 CRTC 为 4096×2160 @ 30 Hz，fb0 virtual size 4096×2160；enlightenment、homescreen runner、SystemUI.dll 进程存在。A2 原始记录仅有 4096×2160 framebuffer，未保存完整活动刷新率和 UI 像素，因此严格 UI/显示等价仍 UNKNOWN。
- 开测前 privilege-checker-integrity.service 已 failed，日志显示 /run/dlconf.dat 打开错误、备份不可用及策略数据库恢复失败，路径与当前 Baseline 新 boot 的失败相似。**不能判其由 Safe ICF 引入，也不能宣布安全通过。**本轮没有追查根因、修复或重启服务。启动时还见 Wi-Fi tethering manager 错误日志，是否为镜像间新增 UNKNOWN；最终 failed-unit 列表仅列该安全服务。
- 本轮测试窗口的 error 级 journal 条目在前后相同（除日志头时间），未观察到新 loader 错误、崩溃或 OOM。LWE 探针 6 次均退出 0，子进程 reaped/pid_absent；nsjail 基础正例输出 PIDs left: 0。结束后同一 boot/image/HDMI，SDB root off 成功，最终 UID 5001，无 pilot_probe、loader_smoke、nsjail 残留进程。raw evidence 及 SHA-256 见 raw-evidence-sha256.json。

## 三轮 Idle：采用一次有效补采

与 A2 完全相同的 G0 capture.py/analyze.py 哈希分别为 7cee6bd6034386bb4d5d92b2ccb289558484db8dfef177bb576905113eec4c77 和 e3d732737a5266dce7965186dc55263235da9bf0663680ff5387da3ecca23fed。首次 g0/ 三轮中第 1 轮 homescreen runner 的 maps/smaps 在非原子读取时漂移，被解析器正确排除；该组稳定 cohort 只有 48 人，约 155 MiB 的 PSS **无效，不参与比较**，原始数据保留。只补采一次 g0_repeat/，三轮均为稳定 49 进程；与 A2 按 exe/name/UID 的多重集合无新增/缺失。下表是有效组逐轮值与中位数，KiB；完整数据在 idle-ab-raw.csv。

| 指标 | A2 Baseline 三轮 | Safe ICF 三轮 | 中位数差值 |
|---|---|---|---:|
| 稳定 cohort PSS | 211189 / 212029 / 212242 | 211880 / 212057 / 212268 | +28 |
| Private Dirty | 172840 / 171812 / 172024 | 172080 / 172256 / 172468 | +232 |
| Shared Clean，VMA 观察求和 | 141436 / 141496 / 141496 | 165464 / 165464 / 165464 | +23968 |
| 代码 RSS，VMA 观察求和 | 137940 / 138008 / 138008 | 156284 / 156284 / 156284 | +18276 |
| SwapPss | 712 / 712 / 712 | 712 / 712 / 712 | 0 |
| MemAvailable | 6916584 / 6963896 / 6904428 | 6881140 / 6831492 / 6897312 | −35444 |

cohort PSS 为用户进程求和，不含内核/GPU；Shared Clean 与代码 RSS 是多进程 VMA 观察总量，不是去重物理页。A2 不同 boot 的 CoreCLR/JIT 代码驻留已证明明显波动；当前服务/UI 画面状态也未严格匹配，故 **SYSTEM_MEMORY=INCONCLUSIVE**。不能把 +28 KiB 解释为真实 ICF 内存回退或收益。

| Idle ELF，三进程聚合 | A2 PSS / 代码 RSS / 代码 PSS | ICF PSS / 代码 RSS / 代码 PSS | Private Dirty A2→ICF |
|---|---:|---:|---:|
| libcoreclr.so | 364 / 200 / 73 KiB | 356 / 276 / 105 KiB | 84→88 KiB |
| libclrjit.so | 126 / 312 / 102 KiB | 45 / 72 / 21 KiB | 0→0 KiB |

两 ELF 均被 3 个进程映射。CoreCLR 代码驻留反而上升，JIT 下降；这与静态 .text 缩小不能直接建立运行时因果。RELRO 文件偏移交叠 VMA 的 CoreCLR PSS/Dirty 为 246/84→242/88 KiB，JIT 为 21/0→21/0 KiB；这些包含整个 VMA，只是代理上界，并非精确 RELRO 物理页。

## LWE common-impl 1.6.0：局部映射与加载

使用 A2 原 pilot_probe 哈希 0de539f0d07a32c57dd6956fb4c71547dc1ca1499e268271baddad69f74be6d1，在 owner 私有目录恢复后校验上传前后哈希。与 A2 相同绝对路径、三次独立性能进程和三次独立内存进程、15 秒子进程 deadline/2 秒升级、256 MiB 地址空间和外层 25 秒 timeout。每次先用 mincore 确认**目标文件**页全部驻留；依赖缓存不保证同等热度。内存样本的加载时间不纳入性能判断。数据见 lwe-ab-raw.csv、lwe-performance.csv、lwe-memory.csv、ab-comparison.csv 与 relro-ab.csv。

| 指标，中位数 | A2 Baseline | Safe ICF | 观察差值 |
|---|---:|---:|---:|
| 目标库映射 PSS/RSS | 4036/4036 KiB | 3932/3932 KiB | −104/−104 KiB（−2.58%） |
| 目标代码映射 RSS/PSS | 1856/1856 KiB | 1804/1804 KiB | −52/−52 KiB（−2.80%） |
| 目标 Private Dirty | 672 KiB | 656 KiB | −16 KiB |
| RELRO 重叠 VMA Private Dirty | 672 KiB | 656 KiB | −16 KiB（代理口径） |
| 整探针进程 PSS | 12825 KiB | 12188 KiB | −637 KiB，含依赖/进程状态 |
| dlopen 时延 | 173887.741 µs | 176557.259 µs | +2669.518 µs（+1.54%） |
| loader CPU | 172372 µs | 174773 µs | +2401 µs（+1.39%） |
| minor fault | 3888 | 3866 | −22 |
| major fault，中位数 | 0 | 0 | 0 |

两组内存试验各 3 次，目标库、代码与 Private Dirty 的读数各自三次一致。因此 **LWE 局部映射减少是本次可重复观察**，且方向与静态 ICF 的 .text −316652 B、.data.rel.ro −18600 B 一致；实际减少远小于静态节字节，不能外推系统 PSS。RELRO VMA 的 −16 KiB 与目标 Private Dirty 变化重合，不应再次相加。仍只有一次 A2→ICF 镜像顺序，没有反向重复刷机和业务负载，因果及长期效果未正式验证。

性能原始时延：A2 为 591430.148 / 173851.593 / 173887.741 µs，ICF 为 509032.445 / 176046.833 / 176557.259 µs。两组首样本分别有 94 与 83 次 major fault，说明依赖缓存不同；后两次 major fault 均 0。小样本约 +1–2% 的时延/CPU 观察不足以判定性能回退或无回退，**PERFORMANCE=INCONCLUSIVE**，未删除首样本。

## 有限功能、安全与下一步

LWE loader_smoke 在候选上完成 3 次 dlopen/dlclose、缺符号和缺库错误路径，退出 0；nsjail --help 及 10 秒外层/5 秒内层的 namespace 正例退出 0，输出 BASELINE_NJ_OK、PIDs left: 0。完整 LWE UI/JS/渲染/网络/媒体、CoreCLR/JIT 业务、nsjail seccomp/cgroup/Smack 正负例以及 EHABI 异常展开，均没有本轮经核实的同版本真机 oracle，标记 **NOT_TESTED**。有限 loader/namespace 成功不抵消启动安全服务失败。

| 门禁 | 状态 |
|---|---|
| IMAGE/ELF/LOADER IDENTITY | PASS |
| DRM/HDMI/EDID 与最近 Baseline 准备状态 | PASS（UI 像素/严格 A2 刷新率 UNKNOWN） |
| LWE 局部映射内存 | 3/3 一致的探索性下降；正式无回退 INCONCLUSIVE |
| CoreCLR/JIT Idle 局部内存 | INCONCLUSIVE（代码驻留漂移） |
| System PSS、性能 | INCONCLUSIVE |
| 有限 LWE loader 与 nsjail namespace | PASS（仅已测入口） |
| 安全服务及完整安全 | BLOCKED |
| 完整业务、EHABI、长期稳定性 | NOT_TESTED |
| 产品级 Safe ICF No-Regression | BLOCKED |

**建议：**保留 Safe ICF 作为后续产品验证候选，优先建立服务正常且 UI/工作负载固定的 Baseline 和 ICF 配对，再复测 LWE 的代码驻留与 RELRO 私有页并完成真实业务、异常展开及安全门禁；CoreCLR/JIT 应有可固定执行量的业务场景。当前不启用产品推广，不将本次 ELF/代码节缩小直接称为整机内存收益。设备测试已结束，请用户手动刷回 Baseline；Codex 不执行刷机。Baseline 1247737 的本地归档为 /home/linhao/lss/LLD_Optimization/experiments/quickbuild_image_validation/matched_baseline_1247737/downloads/tizen-unified-toolchain_20261203.094314_tizen-headed-armv7l.tar.gz，本轮重核 SHA-256 为 3a47ea9c7ea05c3f9756ecd265694996a04cc52e23e269c1f0ff93f46c536207。

## 证据与方法

raw-evidence-sha256.json 收录本轮 41 份本地原始命令、smaps 快照及探针日志的文件哈希；完整 /proc 与 journal 原文只保留 workspace。公开派生文件包括 g0_repeat/aggregate.json、capture-manifest.json、restore.json，首组 g0/aggregate.json，idle-ab-raw.csv、target-idle-ab-raw.csv、lwe-ab-raw.csv、ab-comparison.csv、relro-ab.csv、cohort-diff.csv、compatibility-matrix.csv、method-identity.json。分析脚本 analyze_ab.py、analyze_lwe.py、relro_overlap.py、summarize_relro.py 与固定 probe/smoke 脚本保留。未修改 A2 或既有静态报告。
