# P0 Safe ICF 真机测试准备：.25 Baseline 只读准入

**结论：测量工具和 Safe ICF 镜像身份已准备；正式真机 A/B 当前 BLOCKED。**本轮只连接 192.168.108.25:26101，未连接 .13，未刷机、重启、修改显示/安全/系统文件，也未重复 geocoding/LWE RELR 加载或大量 Idle 采样。SDB 初始与最终 UID 均为 5001；两次短时 debug root 只读检查均执行 root off。完整设备原始日志留在当前 workspace，公开证据仅派生数据与 SHA-256 清单。

## 当前 Baseline 与显示

设备仍报告 headed ARMv7l Baseline 1247737、build ID tizen-unified-toolchain_20261203.094314，内核 6.12.80-arm-rpi4-v7l，4 KiB 页。本次 boot ID 为 9521563c-cf21-4874-b276-2ff91def5439，**不同于 A2 的 boot ID**；设备在两轮之间发生过新的启动，本轮未执行重启。

| 只读证据 | 当前值 |
|---|---|
| HDMI-A-1 | connected / enabled |
| 活动 DRM CRTC | pixelvalve-2，enable=1，active=1 |
| 活动模式与刷新率 | 4096×2160 @ 30 Hz；DRM state 的 mode 为 30 / 297000 / 4096×2160 |
| fb0 virtual size | 4096×2160 |
| 主 framebuffer | enlightenment 分配，AR24，4096×2160，35,389,440 B；另有 4096×213 叠加层 |
| EDID SHA-256 | a00f89e53ce058b857a4e6f693de191513ae83617750deadfd6d0da894197f1c |
| UI 进程 | enlightenment、homescreen runner、SystemUI.dll 和 dotnet-hydra-loader 在进程表中；实际屏幕像素内容未自动验证 |

A2 同为 4096×2160，A1/RELR 仅记录 fb0 3840×2160，未记录完整活动 mode/刷新率/EDID/UI 画面。当前 4096×2160@30 是可记录和检查的工作模式，**尚未证明跨镜像或重启可自动固定**。本轮没有改变模式，也没有找到经实测的无配置修改强制固定命令。可执行的最小控制是固定同一 HDMI 端口/显示器/线缆，刷机后比对 EDID SHA、活动 DRM mode、fb0、UI 进程与人工确认的同一画面；任一不符，停止正式 A/B，重新采集匹配的 Baseline。若将来要求强制选定 3840×2160，需另获显示配置操作授权并重新建基线。

## 安全服务门禁

本次只读 systemctl 显示 privilege-checker-integrity.service 为 ActiveState=failed、Result=exit-code、ExecMainStatus=1。当前 Baseline 启动日志显示 /run/dlconf.dat open error、策略数据库检查失败，随后备份也因同一打开错误被判不可用，恢复失败。这与先前 RELR 复测的**失败路径相似**；A2 Baseline 上一次启动则恢复成功。故“服务失败仅发生在 RELR 镜像”已被本次 Baseline 反例推翻，**但具体启动时序/文件状态及任何 Toolchain 作用仍 UNKNOWN**。按用户要求，本轮不继续追查根因，也不修复或重启服务；RELR 安全推广及正式 Safe ICF 安全无回退验收仍 BLOCKED。

## CoreCLR、CLR JIT 与 LWE 暴露

本轮仅做一次有界当前进程 maps/smaps 观察，不重复 G0 三轮。对 PID/starttime、maps/smaps 一致性和同一 boot ID 作了检查；3 个进程映射 CoreCLR/JIT，LWE common-impl 在 Idle 未映射。当前值与 A2 均为 Baseline，但启动和页面驻留不同，不能混为同一统计样本。

| 目标 ELF，三进程聚合 | A2 PSS / 代码 RSS | 当前 PSS / 代码 RSS | 当前 Private Dirty | 当前 RELRO 重叠 VMA PSS / Dirty |
|---|---:|---:|---:|---:|
| libcoreclr.so | 364 / 200 KiB | 289 / 72 KiB | 84 KiB | 246 / 84 KiB |
| libclrjit.so | 126 / 312 KiB | 21 / 0 KiB | 0 KiB | 21 / 0 KiB |
| LWE common-impl | Idle 未映射 | Idle 未映射 | 不适用 | 不适用 |

A2 的独立 LWE 内存探针已有目标 PSS/RSS 4036/4036 KiB、代码 RSS 1856 KiB、Private Dirty 672 KiB；RELRO 重叠 VMA PSS/Dirty 为 672/672 KiB。A2 Idle 的 CoreCLR/JIT RELRO 重叠 VMA 分别为 246/84 与 21/0 KiB。RELRO VMA 指标包含整段 VMA，**不是精确 RELRO 私有物理页**。当前 CoreCLR/JIT 的代码驻留比 A2 更低，证明 Idle 代码 RSS 易受实际执行/缓存状态影响；不应把静态 ICF 节省或 A2→ICF 的单次差值直接当作系统 PSS 收益。

静态匹配证据显示 Safe ICF 的三个目标 ELF SHA 与 Baseline 不同，且 LWE .text −316,652 B、.data.rel.ro −18,600 B、RELRO 覆盖 165→160 页；CoreCLR .text −73,544 B、.data.rel.ro −444 B、RELRO 覆盖 25→24 页；CLR JIT .text −40,328 B、.data.rel.ro −16 B、RELRO 覆盖仍 4 页。这是容量与布局证据，不是设备 RSS/PSS 结果。优先用固定 LWE 加载场景测代码驻留，CoreCLR/JIT 用相同 UI/业务触发条件测量；System PSS 仅作辅助。

## 可运行入口与缺口

- **已核实入口：**A2 使用的 LWE pilot_probe（独立 perf 与 memory 各三次）和 loader_smoke（dlopen/dlclose、缺库/缺符号）；CoreCLR/JIT 在 homescreen/SystemUI 等实际进程中映射；既有 G0、run_leg.sh、measure.py 可按实际 PID 与精确 ELF 路径采样。nsjail 既有 --help 与基础 namespace 正例可作有限安全哨兵。
- **仍缺失：**固定 CLR 业务 READY/oracle、LWE UI/JS/渲染/网络/媒体业务 oracle、完整 nsjail seccomp/cgroup/Smack 正负例，以及自动化 UI 像素验证。未覆盖功能维持 NOT_TESTED，不能宣布产品级安全/功能 PASS。
- 本目录新增 preflight.py（镜像、哈希、显示与安全服务只读门禁）、run_icf_lwe.py（既有参数的 LWE 限时加载试验）和 derive_relro.py（从既有 measure.py full 样本离线提取 RELRO VMA 代理）。脚本已做语法检查；DRM 解析器与 RELRO 解析器分别用本次真实原始记录的离线重包装样本验证。**未在 ICF 设备上运行。**详细命令、停止条件与人工 UI 检查见 RUNBOOK.md。

## 镜像、准入与交付

Safe ICF QB 1246356 headed ARMv7l 归档路径：

/home/linhao/lss/LLD_Optimization/experiments/quickbuild_image_validation/p0/downloads/tizen-unified-toolchain_20261202.093331_tizen-headed-armv7l.tar.gz

本轮重新计算 SHA-256 为 643362c7a9939a2c9a32516f1223e22bf802b2feb638ea52c6871d682ddb8223，与已有官方校验记录一致。预期 ICF ELF SHA 见 preflight.py，来自匹配静态配对数据。

**正式 Safe ICF 测试准入：BLOCKED。**当前 Baseline 安全服务失败，且 A1/RELR 与 A2 的显示模式不同，缺乏严格匹配的正式显示/UI 对照。可以准备用户手动刷入的 ICF 镜像并做限于身份、loader 和测量可行性的探索性检查，但不得将其记为正式安全或系统内存 A/B。进入正式验证的最小条件是：一个服务成功的 Baseline 启动、两张镜像相同 EDID/活动 mode/UI 画面、目标 ELF/loader/libc 哈希匹配、同一已冻结工作负载及可恢复刷机方案。服务仍失败时先交安全组件 owner，保持 BLOCKED；不通过修改系统配置来“修复”实验条件。

原始只读证据包含本次 build/boot/DRM state/service journal/进程 maps/smaps，均为 .local.txt，仅留 workspace；哈希见 raw-evidence-sha256.json。派生的 current-target-mappings.csv 和 current-target-summary.csv 可复核本次映射口径。设备操作已停止，SDB 权限恢复为 UID 5001，无本轮测试进程。
