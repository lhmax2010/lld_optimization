# 匹配镜像 RELR / Safe ICF 真机 A/B 执行指南

本指南仅准备执行；**不授权刷机**。固定 Unified Baseline 1247737、Guarded RELR 和 Safe ICF 的发布镜像 SHA、RPM manifest、loader/libc、实际优化 ELF、ABI/安全审计及可启动回滚镜像后，另取得部署授权。每个 leg 先验证设备 IP/型号、BUILD_ID、ARMv7l、4 KiB 页、loader/libc SHA、boot ID、业务入口、无竞争实验和恢复路径；不满足即停止。不得用旧的跨快照镜像作单变量收益归因。

## 一个内存 leg

以下命令在宿主 workspace 执行。`PID` 必须来自当前 leg 已确认的进程，`ELF` 必须为 `/proc/PID/maps` 中的**精确路径**。`run_leg.sh` 仅采样已经 READY 的进程；业务脚本/操作者必须另存 READY、DONE、功能输出及退出状态。所有输出目录每次使用新路径。

```bash
TOOL=experiments/quickbuild_image_validation/p0/device_memory_tooling
"$TOOL/run_leg.sh" baseline idle "$BASELINE_BUILD_ID" "$PID" "$ELF" 3 "$OUT/baseline-idle-01" idle
"$TOOL/run_leg.sh" relr idle "$RELR_BUILD_ID" "$PID" "$ELF" 3 "$OUT/relr-idle-01" idle
"$TOOL/run_leg.sh" relr webview-ready "$RELR_BUILD_ID" "$PID" "$ELF" 3 "$OUT/relr-webview-01" business
python3 "$TOOL/summarize.py" "$OUT/baseline-idle-01/capture" "$OUT/relr-idle-01/capture" --out "$OUT/combined"
```

为一个**同 PID 的**业务 READY→DONE 区间采集缺页：在业务 READY 后、放行业务前调用一次 `measure.py --repeat 1 --business`；业务完成并保持进程存活时再调用一次。两次使用相同 `--variant`、`--scenario`、`--expected-build-id`、`--pid`、`--elf`，输出目录分别为 `ready/` 和 `done/`，然后：

```bash
python3 "$TOOL/compare_faults.py" --ready "$OUT/ready" --done "$OUT/done" --out "$OUT/business-faults.json"
```

业务 oracle 必须确认完成、输出正确、无崩溃/超时。若进程在 DONE 前退出，记录失败并停止；不能拿下一个 PID 冒充同一业务。加载性能使用独立的 geocoding Pilot 计时方法或组件已有计时入口，**不要在计时窗口并行运行 smaps 采集**。新进程首次加载只叫进程冷启动；文件缓存状态需另有证据才能称冷/热缓存。

## 测量矩阵

| 场景 | 必须验证的业务/映射 | 主测量 |
|---|---|
| Idle | 每张镜像同一 settle 时长；实际映射 ELF SHA 和进程 cohort | 受影响 ELF 的 PSS/RSS、代码 RSS、Private Dirty/Shared Clean、SwapPss；System PSS 辅助 |
| geocoding | 号码解析、地理编码及异常输入；确认实际加载 | RELR metadata 映射 PSS/RSS、加载 CPU、minor/major faults |
| LWE | UI、页面渲染、JS、网络、媒体/插件；确认 common 库 | RELR 文件映射；ICF 代码 RSS/PSS、`.data.rel.ro` 与私有页 |
| Chromium | WRT/webview 页面、JS/V8、网络、媒体/插件；确认 impl/V8 SHA | 当前 RELR/ICF ELF 未变，先核实覆盖缺口；此场景仍可查整镜像副作用 |
| nsjail | namespace、seccomp、cgroup、Smack 正负例 | 安全功能硬门槛；映射内存仅在功能通过后解释 |
| 启动与关键服务 | boot marker、服务 READY、崩溃/OOM/Swap | 启动性能、故障事件、受影响文件映射 |

各镜像按预先固定的交替顺序执行，保存每轮 boot/session/顺序、负载、温度、CPU 频率、缓存证据、映射身份和原始读数。RAM/CPU/时间预算先以短 pilot 决定；不能仅靠 ABBA/BAAB 排除 carryover。功能、loader、ABI、安全和稳定性故障优先于大小/内存收益。小样本 p95 仅描述。若候选 ELF 没有变化，标记该组件 `NO_EXPOSURE`，不要算出“优化收益”。

Idle 系统级 PSS/SwapPss/Private Dirty 和完整进程 cohort 沿用 G0 `capture.py`/`analyze.py` 单独采集；本目录的定向脚本只计算指定 PID 与 ELF，不把单进程数值冒充全系统聚合。正式试验须把 G0 原始快照与定向样本按 boot/session 和映射身份关联。

## 回滚核查

部署前用 `check_identity.py --out baseline-identity.json` 保存 Baseline 的镜像 ID、架构、kernel、页大小、cmdline、loader/libc SHA 和原 SDB UID。获授权回滚后在**同一 .13 设备**执行：

```bash
python3 "$TOOL/check_identity.py" --out "$OUT/rollback-identity.json" --compare "$OUT/baseline-identity.json"
```

`boot_id` 允许因已授权刷机/重启变化；其余身份必须一致。另核对包 manifest、业务 smoke、服务/Crash/OOM/Swap 状态及生产库映射 SHA；任何差异记录并停止下一 leg。`run_leg.sh` 和 `measure.py` 不刷机、不清理设备文件、不触碰系统设置；SDB root 只为只读跨进程 `/proc`，退出时恢复原状态。
