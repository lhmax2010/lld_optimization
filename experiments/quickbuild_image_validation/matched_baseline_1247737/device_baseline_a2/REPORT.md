# QB 1247737 Baseline A2 真机复测与安全服务核查

**结论：A2 的目标库局部基线已恢复；整机内存差值不能归因于 RELR；安全服务回归仍未排除。**本次仅操作 `192.168.108.25:26101`，镜像为 headed ARMv7l `tizen-unified-toolchain_20261203.094314`。A1 指[接显示器 Baseline](../device_baseline/display_connected_recheck/REPORT.md)，RELR 指[1245047 有效复测](../device_relr_1245047/retest_01/REPORT.md)。三组数据均保留，不覆盖原报告。

## 身份、显示与方法

- A2 boot ID `7e7acab5-9693-4dce-ad22-ac20d69b3d9e`，硬件串号与网卡地址组合 SHA-256 `cacc8d80707ac1a4d2ae4394fe7f9ff313de5364455156ae61a19ee62530c3e2`，内核 `6.12.80-arm-rpi4-v7l`，页大小 4096 B。SDB 初始及最终 UID 5001。实际 loader `/usr/lib/ld-linux.so.3` SHA-256 `d7039e125c02fc92c2432474ff50c9f5eb487be08bda8013035677b8803bfe63`，libc SHA-256 `c81b7a9460550c3715e6ffdfd490b1afdb43fa7a4a12244fd1c9833c00d9fe97`；目标 ELF 哈希见 `preflight-raw.local.txt` 的本地证据和 `method-identity.json`。前后均为 HDMI-A-1 `connected/enabled`。
- **显示几何不一致：**A1、RELR 的 fb0 virtual size 均为 `3840×2160`；A2 为 `4096×2160`，只读 DRM state 也显示活动 framebuffer 为 `4096×2160`。用户确认是同一套设备且未手动调整，可能是启动时自动协商，具体原因 **UNKNOWN**。A1/RELR 未记录活动 DRM mode 的刷新率或 UI 帧内容，故严格显示/UI 等价性 **UNKNOWN**。没有修改显示设置。A2 活动 DRM framebuffer 由 enlightenment 分配，homescreen 的 libapp/libflutter_engine 均有映射；实际屏幕内容与刷新率未由本次只读证据确认。
- G0 `capture.py` 和 `analyze.py` 与 A1/RELR 逐字节相同，SHA-256 分别为 `7cee6bd6034386bb4d5d92b2ccb289558484db8dfef177bb576905113eec4c77` 和 `e3d732737a5266dce7965186dc55263235da9bf0663680ff5387da3ecca23fed`。三次 Idle、三次独立性能试验和三次独立内存试验均沿用原采集/超时参数；探针前后增加 boot、硬件、显示和哈希守卫，不计入子进程 `dlopen` 时间。性能与 smaps 内存采样分开。目标文件页由 `mincore` 确认驻留，但依赖缓存未完全固定。
- 刷机后私有目录消失，仅在 `/opt/usr/home/owner/media/lld-baseline-1247737-2c` 恢复两份既有探针，上传前后哈希一致；未替换系统库。探针子进程 15 秒 deadline、2 秒升级终止、256 MiB 地址空间上限，外层 `timeout -k 2 25`；12 次均退出 0 且 `reaped/pid_absent`。SDB root 仅用于授权的只读 G0/安全日志及文件元数据采集，之后 `root off` 成功。最终 UID 5001，无探针、loader_smoke、nsjail 残留进程。

## 安全服务：同一早期错误，不同恢复结果

| 证据 | A2 Baseline 1247737 | RELR 1245047 |
|---|---|---|
| `privilege-checker-integrity.service` | oneshot `Result=success`, exit 0，结束时 `inactive/dead` | 开测前已 `failed`, exit 1 |
| 启动早期 `/run/dlconf.dat open error` | 存在 | 存在 |
| `/opt/dbspace/.policy.db` 首轮完整性检查 | 因上述打开错误失败，被移至 `.policy.db-failed` | 同类失败 |
| 备份恢复 | 从 `/usr/share/privilege-manager/.policy.db.bkup` 恢复成功 | 备份也因 `dlconf.dat` 打开错误被判不可用，恢复失败 |
| 最终服务结果 | `Succeeded` | `Failed with result 'exit-code'` |

A2 的当前 `/opt/dbspace/.policy.db` 为 mode 0660、root:security_fw、Smack `System::Privileged`、24,576 B，SHA-256 `c2943300c605b7c11a033527fe03caa3536da348a11271ccb34f68698a7bb776`；备份为 mode 0660、root:security_fw、Smack `System`，同尺寸同哈希。`.policy.db-failed` 为 mode 0640、security_fw:security_fw、Smack `System::Privileged`，同哈希。A2 当前 `/run/dlconf.dat` 存在，mode 0644、root:root、Smack `_`，但其后来存在**不能证明**服务启动时已可打开。日志中的“damaged”源于检测时的打开错误，不能据此认定数据库字节确实损坏。Candidate 备份文件的实机哈希未记录，不能断言两镜像备份内容相同。

服务单元只读核查显示 `Requires=local-fs.target`、`After=local-fs.target`、`Before=basic.target`、`DefaultDependencies=no`，以 `security_fw` 身份、`SmackProcessLabel=System::Privileged` 执行，`NoNewPrivileges=true`。这些启动顺序条件尚不能证明 `/run/dlconf.dat` 在服务执行时已经就绪。A1 未记录此服务状态。A2 证明“启动早期 `dlconf.dat` 错误”并非 RELR 镜像独有；但 RELR 镜像的备份恢复失败也不能由这次 A2 成功排除。服务依赖时序、文件可用性及安全标签的直接根因 **UNKNOWN**，是否由 RELR 引入 **UNKNOWN**。在没有重复受控启动及组件 owner 诊断前，**SECURITY_NO_REGRESSION=BLOCKED**；本轮没有修复、重启或关闭服务。

## Idle 三轮与 A1/RELR/A2 对照

均为稳定的 49 个用户进程 cohort；A1、RELR、A2 按 exe/name/UID 的多重集合相同。A2 三轮完整原始值在 `idle-a1-relr-a2.csv`，下表为中位数，单位 KiB。PSS 为进程求和，不含内核/GPU；Shared Clean 与代码 RSS 是各 VMA 观察值之和，不能再作为去重物理页相加。非原子 `/proc` 读数已按原解析器验证 PID/starttime、maps/smaps 及字段完整性。

| 指标 | A1 | RELR | A2 | RELR−A1 | RELR−A2 |
|---|---:|---:|---:|---:|---:|
| cohort PSS | 214861 | 213811 | 212029 | −1050 | +1782 |
| Private Dirty | 172564 | 174176 | 172024 | +1612 | +2152 |
| Shared Clean | 155652 | 153232 | 141496 | −2420 | +11736 |
| 代码 RSS | 150076 | 148200 | 138008 | −1876 | +10192 |
| SwapPss | 704 | 724 | 712 | +20 | +12 |
| MemAvailable | 7081608 | 6878928 | 6916584 | −202680 | −37656 |

A2 对 A1 的 cohort PSS **−2832 KiB**，尽管两者都是 Baseline；A2 反而比 RELR 低 **1782 KiB**。A2 对 A1 的 MemAvailable **−165024 KiB**，接近此前 A1→RELR 的 **−202680 KiB**。所以 A1/RELR 的整机 PSS 或 MemAvailable 差值不是可归因的 RELR 收益。三组期间显示 framebuffer 几何、页面驻留及系统缓存状态不同；本次不做显著性声明。

现有 meminfo 中位数显示 A1→A2：MemFree **−123140 KiB**、Shmem **+152952 KiB**、Cached **+113180 KiB**、AnonPages **+96 KiB**、Slab **+552 KiB**、CmaFree **−8972 KiB**。A1→RELR 的 Shmem **+192528 KiB**，A2→RELR 为 **+39576 KiB**，方向与 MemAvailable 变化一致。**Cached 包含 shmem 等页，不可与 Shmem 简单相加**；MemAvailable 是内核启发式估计。这些读数支持缓存/共享内存及设备状态差异是主要混杂因素，不足以逐页归因。逐轮原始字段见 `meminfo-a1-relr-a2.csv`。

### CoreCLR 与 CLR JIT

两文件在各组三次均被 3 个进程映射。下表为同一 ELF 在 3 进程中映射的逐轮合计中位数，KiB。

| ELF / 指标 | A1 | RELR | A2 |
|---|---:|---:|---:|
| CoreCLR PSS | 1184 | 335 | 364 |
| CoreCLR RSS | 1852 | 828 | 908 |
| CoreCLR 代码 RSS | 1124 | 228 | 200 |
| CoreCLR Private Dirty | 84 | 76 | 84 |
| CLR JIT PSS | 1214 | 111 | 126 |
| CLR JIT RSS | 1416 | 348 | 396 |
| CLR JIT 代码 RSS | 1240 | 264 | 312 |
| CLR JIT Private Dirty | 0 | 0 | 0 |

**A2 的两个 Baseline ELF 回到 RELR 附近的低驻留状态，没有回到 A1。**差值主要发生在代码页驻留；此前静态配对两库 `.text` 大小未变。故 A1→RELR 的 CoreCLR/JIT 映射 PSS 差不能当作 RELR 效应；更不能外推系统 PSS。RELRO 文件偏移交叠 VMA 的独立观察值在 `relro-overlap-vmas.csv`，只作为包含 RELRO 的 VMA 代理上界，非精确 COW 页。

## 独立加载：局部恢复与限制

每组件每组 3 次独立新进程；表中性能取独立计时试验中位数，映射内存取另一组 smaps 试验中位数。单位分别为 µs / KiB，完整逐轮值和差值见 `probe-comparison.csv` 及各探针 CSV。

| 目标/指标 | A1 | RELR | A2 | RELR 对 A2 |
|---|---:|---:|---:|---:|
| geocoding `dlopen` | 15013.981 | 10344.945 | 15491.537 | −5146.592 (−33.22%) |
| geocoding loader CPU | 15047 | 10316 | 15485 | −5169 (−33.38%) |
| geocoding minor / major faults | 1543 / 0 | 799 / 0 | 1543 / 0 | −744 / 0 |
| geocoding 目标 PSS/RSS | 4576 | 1600 | 4576 | −2976 (−65.04%) |
| geocoding 目标 Private Dirty | 1524 | 1524 | 1524 | 0 |
| LWE common-impl `dlopen` | 177040.574 | 172392.759 | 173887.741 | −1494.982 (−0.86%) |
| LWE loader CPU | 175434 | 170587 | 172372 | −1785 (−1.04%) |
| LWE minor / major faults，中位数 | 3888 / 0 | 3563 / 0 | 3888 / 0 | −325 / 0 |
| LWE 目标 PSS/RSS | 4036 | 2904 | 4036 | −1132 (−28.05%) |
| LWE 目标 Private Dirty | 672 | 672 | 672 | 0 |

A2 的 geocoding 性能原始值为 **25990.204 / 15491.537 / 14798.204 µs**；LWE 为 **591430.148 / 173851.593 / 173887.741 µs**。LWE 第一次有 **94 major faults**，虽目标文件页在计时前驻留，依赖缓存显然未保持同等热度；不能将三次样本全称为严格热缓存。未删除这两次首样本。两个目标库自身 PSS/RSS 和 Private Dirty 在 A1、A2 逐轮完全一致，RELR 方向与此前局部测试一致，说明局部结果可重复；小样本时延和不同镜像构建输入仍不能构成正式因果/非劣效证明。

LWE `loader_smoke` 进行了三轮 dlopen/dlclose、缺库和缺符号错误路径，退出 0；nsjail `--help` 和 10 秒外层/5 秒内层的 namespace 基础正例退出 0，输出 `BASELINE_NJ_OK` 与 `PIDs left: 0`。geocoding 真正号码解析/地理编码 oracle、LWE UI/JS/网络/媒体业务和 nsjail seccomp/cgroup/Smack 安全正负例仍 **NOT_TESTED**。无本轮探针崩溃或 loader error，不能替代完整功能与安全验收。

## 验收与下一步

| 项目 | 结论 |
|---|---|
| A2 设备/镜像/loader/libc/ELF 身份 | PASS |
| A2 三轮稳定 Idle / 进程 cohort | PASS（49 个身份对应） |
| A2 局部加载与基础 smoke | PASS（限定已测入口） |
| geocoding/LWE Baseline 局部复现 | PASS（映射 PSS/Private Dirty；性能只作描述） |
| RELR 局部映射 PSS 下降 | 重复观察到；正式因果性 **INCONCLUSIVE** |
| RELR 整机 PSS/MemAvailable 改善 | **INCONCLUSIVE**，A2 Baseline 自身漂移更大 |
| 安全服务 No-Regression | **BLOCKED**，RELR 恢复失败、根因 UNKNOWN |
| 同显示模式正式 A/B | **BLOCKED**，A2 活动 framebuffer 与 A1/RELR 不同 |
| 全业务功能/长期稳定性 | **NOT_TESTED** |
| Safe ICF 正式真机 A/B 准入 | **BLOCKED**；可待用户手动刷机后做有界探索，但不得作为正式匹配 A/B |

建议在 Safe ICF 正式比较前，固定并记录活动 DRM mode/刷新率和同一 UI 画面，在每张镜像启动时只读核验 `privilege-checker-integrity.service`、`dlconf.dat` 可用时序及备份身份；若再失败立即停止功能/安全验收并交组件 owner。保持相同探针和 G0 方法，优先测受 ICF 影响 ELF 的实际代码驻留及 `.data.rel.ro` 相关页；系统 PSS 仅辅助。**下一张需用户手动刷入的 Safe ICF 镜像**为 `/home/linhao/lss/LLD_Optimization/experiments/quickbuild_image_validation/p0/downloads/tizen-unified-toolchain_20261202.093331_tizen-headed-armv7l.tar.gz`，SHA-256 `643362c7a9939a2c9a32516f1223e22bf802b2feb638ea52c6871d682ddb8223`，先前已与官方 SHA256SUMS 校验。Codex 本轮未刷机，已停止设备操作。

## 证据

- 本地原始：`preflight-raw.local.txt`、`security-readonly-raw.local.txt`、`backup-and-drm-raw.local.txt`、`g0/snapshot-{1,2,3}.txt.gz`、12 份探针日志、smoke 日志、`postcheck.local.txt`；SHA-256/字节数见 `raw-evidence-sha256.json`。原始完整 /proc 与日志只保留在 workspace，不上传公共仓库。
- 可公开复核的派生数据：`idle-a1-relr-a2.csv`、`idle-comparison.csv`、`target-mappings-a1-relr-a2.csv`、`meminfo-a1-relr-a2.csv`、`probe-comparison.csv`、逐目标探针 CSV、`g0/aggregate.json`、`g0/capture-manifest.json`、`g0/restore.json`、`method-identity.json`。脚本为 `run_a2.py`、`run_smoke.py`、`analyze_trials.py`、`summarize_a2.py`、`compare.py` 和原 G0/RELRO 解析器。
