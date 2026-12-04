# Safe ICF .25 真机执行卡（仅准备，尚未执行）

## 准入

设备固定为 192.168.108.25:26101，用户负责手动刷入 QB 1246356 headed ARMv7l。本轮 Baseline 的安全服务已失败，不能直接用当前启动作为正式安全或内存 A/B 基线。正式 A/B 前，应在 Baseline 与 Safe ICF 各自记录安全服务成功、同一 HDMI-A-1、EDID SHA-256 a00f89e53ce058b857a4e6f693de191513ae83617750deadfd6d0da894197f1c、活动 DRM mode 4096x2160@30、fb0 4096,2160，以及人工确认的同一 UI 画面。

本轮只建立只读门禁，没有跨重启强制固定显示模式的机制。若启动后协商为 3840x2160，或 EDID/UI 不同，停止正式配对并重新采集匹配 Baseline。当前无法自动验证屏幕像素内容。

手动刷入 Safe ICF 后，先运行：

~~~sh
python3 experiments/quickbuild_image_validation/matched_baseline_1247737/safe_icf_device_prep/preflight.py \
  --leg icf \
  --out experiments/quickbuild_image_validation/matched_baseline_1247737/safe_icf_device_prep/legs/icf-preflight-01
~~~

preflight.py 只读核对 .25、镜像、ARMv7l、4 KiB 页、loader/libc/三目标 ELF 哈希、安全服务、HDMI/EDID、DRM mode、UI 进程及 boot ID；短时 SDB debug root 在 finally 中恢复 UID 5001。服务失败时输出 BLOCKED。通过只表示技术准入，UI 画面仍须人工确认。

## 固定场景与工具

| 场景 | 已有入口 | 读数 | 功能边界 |
|---|---|---|---|
| Idle | A2 G0 capture.py/analyze.py，每镜像三轮 | 同一 cohort 的目标 PSS/RSS、代码 RSS、Private Dirty、Shared Clean、SwapPss；System PSS 辅助 | 需相同 UI/后台状态；当前服务失败的启动不作正式安全对照 |
| CoreCLR/JIT | SystemUI、dotnet-hydra-loader 的真实映射进程；既有 device_baseline/run_leg.sh 和 measure.py | 单进程目标代码 RSS/PSS、RELRO 重叠 VMA、进程 minor/major fault | 仅 Idle/自然业务驻留；无固定的 CLR 业务 READY/oracle |
| LWE common-impl | 既有 pilot_probe、loader_smoke，每种模式三独立进程 | 目标 PSS/RSS、代码 RSS、RELRO 重叠 VMA、加载 CPU/时延、缺页 | 可测 dlopen/dlclose、缺库/缺符号；UI/JS/渲染/网络/媒体仍 NOT_TESTED |
| nsjail 安全哨兵 | 既有 --help 与 5 秒 namespace 基础正例 | 退出码、子进程回收 | seccomp/cgroup/Smack 正负例未准备，不能记 SECURITY PASS |

复用 A2 pilot_probe SHA-256 0de539f0d07a32c57dd6956fb4c71547dc1ca1499e268271baddad69f74be6d1、loader_smoke SHA-256 849b512da440ed9bcff9e21bb794ec211bb23b74d435351a73bb7faa4a5df44e。刷机后若私有目录消失，只在既有设备私有目录恢复相同哈希的探针，不替换系统库。性能与 smaps 内存采集分开。

已有 run_leg.sh 的参数形式：

~~~sh
experiments/quickbuild_image_validation/matched_baseline_1247737/device_baseline/run_leg.sh \
  icf coreclr-idle tizen-unified-toolchain_20261202.093331 PID \
  /usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so 3 \
  experiments/quickbuild_image_validation/matched_baseline_1247737/safe_icf_device_prep/legs/icf-coreclr-idle idle
~~~

PID 必须在该次启动从实际 /proc/PID/maps 确认，不得沿用本报告的 PID。CLR JIT 同样单独采样。run_leg.sh 要求输出目录不存在，SDB root 采样后自动恢复。LWE 独立加载只在 preflight 与人工 UI 检查通过后运行：

~~~sh
python3 experiments/quickbuild_image_validation/matched_baseline_1247737/safe_icf_device_prep/run_icf_lwe.py \
  --preflight experiments/quickbuild_image_validation/matched_baseline_1247737/safe_icf_device_prep/legs/icf-preflight-01/result.json \
  --ui-confirmed \
  --out experiments/quickbuild_image_validation/matched_baseline_1247737/safe_icf_device_prep/legs/icf-lwe-probes-01
~~~

run_icf_lwe.py 保留 A2 的三次 perf、三次 memory、相同探针参数/超时及哈希和 boot 守卫。独立错误路径沿用原命令：

~~~sh
timeout -k 2 20 /opt/usr/home/owner/media/lld-baseline-1247737-2c/loader_smoke /usr/lib/lwe/common/liblightweight-web-engine.common-impl.so
~~~

不得把加载测试写成完整 LWE 业务 PASS。现有 measure.py 的 full 样本可用以下离线命令提取 RELRO 文件偏移交叠 VMA：

~~~sh
python3 experiments/quickbuild_image_validation/matched_baseline_1247737/safe_icf_device_prep/derive_relro.py \
  --capture CAPTURE_DIR --variant icf --out OUTPUT.csv
~~~

该脚本使用 ICF 静态 ELF 布局；VMA 指标只是上界代理，不是精确 RELRO 物理页。A2 Baseline 已有 relro-overlap-vmas.csv。原始 /proc 留在 workspace，公开提交只含派生结果和哈希清单。

若显示、服务、ELF 身份改变，或发生 loader 错误、崩溃、OOM、设备断线、进程不能回收，立即停止。后续若 ICF 无法启动，用户依既有介质手动刷回已校验 Baseline。Codex 不改系统服务、显示配置、loader、库、governor 或缓存，也不触发 QuickBuild。
