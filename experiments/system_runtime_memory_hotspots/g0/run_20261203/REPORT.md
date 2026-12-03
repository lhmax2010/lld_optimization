# G0 独立设备准入：系统级热点采集 BLOCKED

日期：2026-12-03（America/Los_Angeles）。本轮只访问获授权的 `192.168.108.13:26101`。**设备已连通且身份匹配，但 SDB 的 `owner`/`User::Shell` 会话没有跨进程读取 `/proc/*/smaps_rollup` 与 `maps` 的权限；完整系统级 G0 快照数为 0。** 因此没有生成 System PSS、Private Dirty、Shared Clean、代码 RSS、SwapPss 或映射进程数热点排名，也没有向 Session C/D 发布新的实测优先级。

## 身份、镜像与空闲准入

| 检查项 | 只读观察 | 判定 |
| --- | --- | --- |
| 授权地址 | `sdb devices` 列出 `.13:26101 device rpi4` | 连接 PASS；列表中的 `.26` 未连接、未查询 |
| 型号/架构 | `Raspberry Pi 4 Model B Rev 1.5`；`armv7l` | 身份 PASS |
| 内核 | `6.12.80-arm-rpi4-v7l` | 已记录 |
| 当前镜像 | Tizen `11.0.0 (Tizen11.0/Unified)`；`BUILD_ID=tizen-unified-toolchain_20261127.023012_tizen-headed-armv7l` | headed ARMv7l PASS；**整镜像文件 SHA256 UNKNOWN** |
| Boot ID | `46298d35-aacf-49b9-a90d-a3affd9710e2` | 已记录，仅标识本次启动 |
| 已安装 RPM | `rpm -qa` 读取 1,251 行，清单 SHA256 `19655f04acbcfd026411f53ff46dc236376e27a5fc97d8676958b071043c1299` | 仅设备包清单身份，不替代镜像 checksum |
| 空闲线索 | 单次 loadavg `0.04 0.16 0.15`，MemAvailable `7,653,748 KiB`，可见进程名未见已知实验标记 | **空闲窗口未充分核验**；没有进行三次稳定 Idle 采样 |
| Swap | `/dev/zram0` 3,246,956 KiB、当次已用 768 KiB | 仅一次预检查，非进程 SwapPss |

原始身份、负载、设备包清单、受限 `ps` 和权限错误输出仅存于本目录 `preflight/`；[admission.json](admission.json)逐文件记录 SHA256 与字节数。公开 GitHub 副本只保留脱敏的准入结论和哈希，不上传完整设备进程清单或 RPM 列表。

## 硬阻断与执行边界

`sdb shell id` 返回 `uid=5001(owner)`、Smack `User::Shell`。直接只读 `cat /proc/1/smaps_rollup` 和 `cat /proc/1/maps` 均输出 `Permission denied`。SDB 命令的宿主返回码为 0，不能以该返回码代替文件读取成功。系统进程的映射不可读，因而即使读取 `owner` 可见的少量进程，也无法计算完整 cohort、全系统 PSS 或共享库映射进程数。

`/usr/bin/su` 存在，但一次限时 `su -c id` 仅提示 `Password:`，8 秒后由宿主 `timeout` 结束；未输入密码、未获得特权会话。随后 `.13` 的 SDB shell 仍可使用，最终可见 `ps` 未显示残留 `su`。没有执行 `sdb root on`、更改设备策略、安装工具、重启、刷机、部署库或写入设备文件；没有启动持久采集器。也没有访问 `.26`。

**最小解除条件**：为这台已授权 `.13` 设备提供经过批准、无需改动设备配置的只读特权命令通道，能够读取所有目标 PID 的 `stat`、`status`、`maps`、`smaps`、`smaps_rollup`，并确认独占空闲窗口。不要在聊天中发送密码。取得权限后先复核当前 boot/image 身份与其他实验占用，再执行至少三轮完整快照；G0 不需要匹配 Baseline 或刷机。

## 本轮状态与移交

| 项目 | 状态 |
| --- | --- |
| 设备连接、型号、架构与 headed 镜像标识 | PASS |
| 完整 Idle 准入 | INCONCLUSIVE |
| 跨 PID `/proc` 映射读取 | BLOCKED：权限不足 |
| 三轮系统快照 | BLOCKED，实际 0 轮 |
| 进程/ELF 热点、映射进程数、System PSS | BLOCKED，无真实数据 |
| 基于 G0 的 RELR/ICF/DSO 裁剪/Visibility 新排序 | BLOCKED；既有静态排序不改称实测 |

Session C/D 可继续使用既有静态候选清单，但**本轮没有新的设备热点排序**。Guarded GC 保持结案；BP、Machine Outliner、通用 COW/Layout 不扩大；不进行 zstd-19 补测。设备后续权限未满足前，G0 停在此处。

## 可复核命令

```bash
timeout 8 sdb devices
timeout 12 sdb -s 192.168.108.13:26101 shell uname -a
timeout 12 sdb -s 192.168.108.13:26101 shell cat /proc/device-tree/model
timeout 12 sdb -s 192.168.108.13:26101 shell cat /etc/os-release
timeout 12 sdb -s 192.168.108.13:26101 shell cat /proc/sys/kernel/random/boot_id
timeout 12 sdb -s 192.168.108.13:26101 shell id
timeout 12 sdb -s 192.168.108.13:26101 shell cat /proc/1/smaps_rollup
timeout 12 sdb -s 192.168.108.13:26101 shell cat /proc/1/maps
```

以上命令仅用于身份与权限准入；完整命令列表及本地原始输出哈希在 `admission.json`。报告没有编造任何内存热点或优化收益。
