# Task A — HarfBuzz / FFmpeg 真实 ARM 设备准入

状态：**BLOCKED（设备不稳定）**。没有上传、运行或清理测试载荷；没有进行性能/内存测试。仅访问授权序列号 `192.168.108.26:26101`。

2026-12-08 UTC 12:21:51 与 12:21:57，两次只读采集显示设备仍为 headed Tizen 11 ARMv7l、snapshot `20261203.094314`，SDB 为 owner UID 5001。`/proc/stat` 的 CPU3 累计用户/系统时间增加约 590 jiffies、idle 仅增加 29 jiffies，六秒窗口约 **95.3% 忙**；CPU2 同期仅约 2.8% 忙。因单核持续高负载，不能确认稳定空闲及性能独占。可见 `ps` 输出未发现本项目 benchmark 进程，但 SMACK 可能限制跨进程观察，不等于独占已证实。

`eth0/carrier_changes` 两次均为 355，六秒内未观察到变化；先前报告记录过约 36 秒周期的链路波动，本次窗口不足以证明该问题已经消失。按任务停止条件，发现 CPU3 异常后立即结束设备操作，没有延长采样或开始测试。loader/libc 及私有载荷在本轮未重新核验，标为 UNKNOWN；先前身份仅供背景参考。

原始只读记录：[`preflight_1.txt`](raw/preflight_1.txt)、[`preflight_2.txt`](raw/preflight_2.txt)。本轮没有更改设备权限、文件、网络、CPU governor 或系统设置；SDB 始终为 owner，无需恢复 root 状态。没有本轮创建的设备进程或文件。HarfBuzz/FFmpeg 真机性能、PSS 与功能结果均 **NOT_TESTED**。

最小恢复条件：在设备 owner 确认独占且无单核异常负载的窗口，重新做至少覆盖原链路波动周期的只读稳定性准入；通过后才按既有 [`RUNBOOK.md`](../../thinlto_public_perf/bench/RUNBOOK.md) 先运行两组有界 A/B。不得为了通过准入修改设备配置或强制清除其他进程。
