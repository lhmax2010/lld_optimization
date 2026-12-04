# Baseline 场景与后续配对条件

设备只允许 `192.168.108.25:26101`。所有新脚本默认且校验该序列号，执行前须核对 `sdb devices`、`check_identity.py` 的镜像/loader/libc/页大小，并确认没有其他实验进程。禁止对 `.13` 发起连接。用户负责手动刷机；本计划不执行部署。性能和内存采样在不同探针进程中运行，不把内存探针的加载时间纳入性能结果。

**显示器条件修正：**首次 Baseline 未连接显示器且未留存 connector 状态。后续接显示器的 Baseline/Candidate A/B，须先只读记录 `/sys/class/drm/*/status`、显示服务身份与空闲状态，并在两张镜像使用相同分辨率/显示连接条件。若条件改变，重新采集 Baseline 的三轮 Idle 与独立加载基线；首次数据仅可作为未接显示器的参考。LWE 图形业务仍需已核实的功能入口。

接显示器的 Baseline 已按此要求在 `display_connected_recheck/` 完成初步复测；候选端仍须核实相同 HDMI、虚拟尺寸和镜像身份。实际 UI 内容尚无自动化 oracle。

## 固定工具和载荷

- `pilot_probe` 原文件：`experiments/relr_device_pilot/execution-01/pilot_probe`；SHA-256 `0de539f0d07a32c57dd6956fb4c71547dc1ca1499e268271baddad69f74be6d1`。
- `loader_smoke` 原文件：`experiments/relr_expansion/lwe/runtime/loader_smoke`；SHA-256 `849b512da440ed9bcff9e21bb794ec211bb23b74d435351a73bb7faa4a5df44e`。
- 设备私有目录：`/opt/usr/home/owner/media/lld-baseline-1247737-2c`，mode 700。下一镜像复用前必须再次核对哈希与目录权限；若手动刷机清除了目录，再按上述哈希重新上传。不得复制 Candidate 库到系统路径。
- 探针流程：独立 owner 进程、每次目标文件页预热及 `mincore` 检查、子进程 15 秒 deadline、2 秒升级终止、256 MiB `RLIMIT_AS`，外层 `timeout -k 2`。记录 `METRIC`、目标映射、退出状态、回收状态及实际 load bias。依赖文件缓存状态仍需单独判定。

## 本轮实际命令模板

以下远端命令均通过 `sdb -s 192.168.108.25:26101 shell` 发出，试验逐次使用独立新进程，原始输出保存在本目录 `.local.txt`。候选镜像上沿用相同路径、次数、超时、探针哈希与解析脚本，先以镜像身份/目标 ELF 哈希确认后运行。

```sh
timeout -k 2 25 /opt/usr/home/owner/media/lld-baseline-1247737-2c/pilot_probe perf /usr/lib/libphonenumber.so.7.0 /usr/lib/libgeocoding.so.7.0
timeout -k 2 25 /opt/usr/home/owner/media/lld-baseline-1247737-2c/pilot_probe memory /usr/lib/libphonenumber.so.7.0 /usr/lib/libgeocoding.so.7.0
timeout -k 2 25 /opt/usr/home/owner/media/lld-baseline-1247737-2c/pilot_probe perf /usr/lib/lwe/common/liblightweight-web-engine.common.so /usr/lib/lwe/common/liblightweight-web-engine.common-impl.so
timeout -k 2 25 /opt/usr/home/owner/media/lld-baseline-1247737-2c/pilot_probe memory /usr/lib/lwe/common/liblightweight-web-engine.common.so /usr/lib/lwe/common/liblightweight-web-engine.common-impl.so
timeout -k 2 20 /opt/usr/home/owner/media/lld-baseline-1247737-2c/loader_smoke /usr/lib/lwe/common/liblightweight-web-engine.common-impl.so
/usr/bin/nsjail --help
timeout -k 2 10 /usr/bin/nsjail -Mo --chroot / --disable_proc --time_limit 5 -- /bin/echo BASELINE_NJ_OK
```

`/usr/bin/time -v` 包裹 LWE loader 与 nsjail help，用于整进程时间/缺页，不视作单次 `dlopen`。上述 nsjail 正例仅证明基础 namespace 启动。独立的业务功能 oracle 尚缺失。

## Idle 与业务内存

- G0 使用本目录 `g0_stable/capture.py` 和 `g0_stable/analyze.py`，先做三次空闲准入；需先由已授权的 SDB debug root 提供跨进程只读 `/proc/*/smaps`，采集后无论成功/失败均 `sdb root off`，核对 UID 恢复为 5001。主数据为三个约 13 秒快照。进程成员/PID 变化由分析器按身份与稳定 cohort 处理。
- 单个 READY 业务进程可使用 `run_leg.sh` 和 `measure.py` 指定 PID、精确 ELF 路径及三次快照；`measure.py` 会检查 PID starttime、maps/smaps、目标哈希、镜像身份与 root 恢复。此路线本轮没有已核实的业务 READY 入口，因此**尚未执行**，不能称为已验证的业务脚本。
- RELRO 重叠统计使用 `relro_overlap.py`，只报告重叠 VMA 指标；不等同精确 PT_GNU_RELRO 私有页。

## 下轮门禁和停止条件

手动刷 Guarded RELR 后，先核实设备仍为 `.25`、headed ARMv7l、预期 Candidate build ID、loader/libc、目标 ELF 哈希及空闲状态。若 loader 报错、候选崩溃、OOM、设备断线或无法清理探针子进程，立即停止测试。沿用本轮 3 次独立加载/内存和 3 次 Idle 快照的初始预算；小样本结果只作探索，不自动宣称产品级无回退。若业务 oracle 仍无，FUNCTIONAL 保留 `NOT_TESTED`。
