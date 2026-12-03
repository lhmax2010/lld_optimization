# G0 系统内存采集：最新状态 PASS

**2026-12-03 权限解除后：** 已在授权的 `.13` RPi4 上用现有 SDB root 调试模式完成三次只读 Idle 快照，进程/ELF 热点已聚合；`sdb root off` 后 UID 恢复为 `5001(owner)`。参见[新实测报告](run_20261203_root/REPORT.md)、[ELF TOP 30](run_20261203_root/elf-hotspots-top30.csv)、[进程 TOP 30](run_20261203_root/process-hotspots-top30.csv)。下面的 BLOCKED 记录是权限解除前的历史状态。

**2026-12-03 更新：** 授权的 `.13` 已连通，身份为 Raspberry Pi 4 Model B、ARMv7l、Tizen headed `20261127.023012`；但 SDB `owner` 无法读取 PID 1 的 `smaps_rollup`/`maps`，故全系统 G0 仍 **BLOCKED**，完整快照 0 轮。见 [本次只读准入报告](run_20261203/REPORT.md)和 [证据摘要](run_20261203/admission.json)。下面保留 2026-12-02 的历史连接失败记录，不将其当作当前设备状态。

2026-12-02 04:49（America/Los_Angeles）；UTC 12:49:54。目标设备仍按已授权的 `192.168.108.13:26101` 处理。

`timeout 8 sdb devices` 仅列出 `192.168.108.26:26101 device rpi4`；`timeout 8 sdb connect 192.168.108.13:26101` 输出 `error: failed to connect to remote target '192.168.108.13'`。后一命令虽然返回码为 0，但输出明确表示连接失败，因此不能按成功处理。原始观察保存于 [admission.json](admission.json)。

`.26` 可能是另一设备或同设备改址；未核对身份前不能假定其受本次授权覆盖。本轮没有对 `.26` 执行任何 `/proc` 读取，没有在目标设备采集 meminfo/smaps/maps/status/swaps。设备 boot ID、镜像版本、空闲状态、其他 Session 是否在使用均 UNKNOWN。按用户约束停止采集。

恢复所需最小条件：确认授权设备当前 SDB 地址，目标连接可用，核对 boot ID/镜像身份并确认当时空闲。只读三次采集只能在上述条件满足后进行；之前的静态 TOP 10 不改称“真实内存热点 TOP 30”。
