# RELR / Safe ICF 真机内存测量准备

**状态：工具与当前镜像短时试跑 PASS；匹配镜像 A/B、业务功能及正式 No-Regression 均 NOT_TESTED。** 本轮仅访问获授权 RPi4 `192.168.108.13:26101`，未刷机、替换库、修改安全策略或运行新业务。Unified Baseline 1247737 的启动由任务给定；本轮没有改变其构建流程。

## 复用与实现范围

- [measure.py](measure.py) 复用 G0 的 `analyze.py` 解析函数和 PID/starttime、`maps`/`smaps` 一致性、rollup PSS 差值检查；按指定 PID 和精确 ELF 路径采集 PSS、RSS、Private Dirty、Shared Clean、SwapPss、代码 RSS、映射 dev/inode/path、`/proc/<pid>/stat` minor/major faults。目标 ELF 在采样前后另行 SHA-256；完整原始 `/proc` 仅写宿主 workspace。
- [run_leg.sh](run_leg.sh) 在**已启动且 READY** 的进程上执行一条 Idle 或业务内存 leg，先后核对镜像、loader、libc 身份。它不启动业务、部署镜像或更换系统库。`measure.py --debug-root` 只在 SDB 原来非 root 时临时切换，`finally` 恢复原 UID。
- [compare_faults.py](compare_faults.py) 可比较同一 PID/starttime、boot、镜像的 READY/DONE 两次计数。采样窗口内的 fault delta 只代表采集窗口，**不能当作业务加载缺页**。业务 READY/DONE 和功能 oracle 由组件测试入口提供。
- [summarize.py](summarize.py) 输出逐轮 CSV 与描述统计；小样本观测 p95 仅作描述。[check_identity.py](check_identity.py) 用于部署前身份固定及获授权回滚后的核对。详细命令与停止条件见 [AB_GUIDE.md](AB_GUIDE.md)。

## .13 当前镜像短时试跑

试跑前 3 次空闲准入检查无已知竞争实验，load1 均低于 1。设备为 `tizen-unified-toolchain_20261127.023012`、ARMv7l、4 KiB 页，boot ID `46298d35-aacf-49b9-a90d-a3affd9710e2`，与 G0 相同 boot。选用稳定 PID 1 的 `/usr/lib/libc.so.6`，dev/inode `b3:02/1244`，SHA-256 `e7306d88638d544fb3e4363947ccbeba0d9d7b169cfcb53ff872de176fb508bc`。选这个只读样本是为了测量采集器，不是 RELR/ICF A/B。

执行命令（均以当前 workspace 为工作目录）：

```bash
python3 experiments/quickbuild_image_validation/p0/device_memory_tooling/check_identity.py --out experiments/quickbuild_image_validation/p0/device_memory_tooling/local-pilot/identity-current.json
python3 experiments/quickbuild_image_validation/p0/device_memory_tooling/measure.py --pid 1 --elf /usr/lib/libc.so.6 --variant current --scenario idle_overhead --expected-build-id tizen-unified-toolchain_20261127.023012 --repeat 3 --interval 2 --mode overhead --debug-root --output experiments/quickbuild_image_validation/p0/device_memory_tooling/local-pilot/overhead
python3 experiments/quickbuild_image_validation/p0/device_memory_tooling/measure.py --pid 1 --elf /usr/lib/libc.so.6 --variant current --scenario idle_repeatability --expected-build-id tizen-unified-toolchain_20261127.023012 --repeat 5 --interval 2 --mode full --debug-root --output experiments/quickbuild_image_validation/p0/device_memory_tooling/local-pilot/repeatability
python3 experiments/quickbuild_image_validation/p0/device_memory_tooling/check_identity.py --out experiments/quickbuild_image_validation/p0/device_memory_tooling/local-pilot/identity-after.json --compare experiments/quickbuild_image_validation/p0/device_memory_tooling/local-pilot/identity-current.json
```

| 试跑 | 样本 | SDB 命令端到端耗时 | 原始输出 |
|---|---:|---:|---:|
| 轻量：stat/status/maps | 3 | 均值 152.988 ms，149.108–158.686 ms | 每次 6,175 B |
| 完整：另读 smaps/rollup | 3 | 均值 183.854 ms，179.892–185.860 ms | 每次 52,699 B |
| 完整重复采样 | 5 | 中位 182.400 ms，181.678–3,597.042 ms | 每次 52,699 B |

交替试跑的完整读数比轻量读数平均多 **30.866 ms**，但两类命令并非裸采集器和严格配对的无扰动实验；此差值包括设备读取、SDB 传输和宿主接收。独立 5 次中一次 3.597 s 离群值，不能把采样命令耗时加入启动或 `dlopen` 计时。设备端采集器瞬时峰值内存本轮 **UNKNOWN**；后续 pilot 应另测，不沿用 geocoding 旧采集器的 PSS。

| 5 次完整重复读数 | PID 1 进程 | libc 映射 |
|---|---:|---:|
| PSS | 2,672–2,673 KiB | 41–42 KiB |
| RSS | 6,072 KiB | 1,240 KiB |
| Private Dirty | 1,688 KiB | 12 KiB |
| Shared Clean | 4,368 KiB | 1,228 KiB |
| SwapPss | 0 KiB | 0 KiB |

每轮 PID/starttime、映射 dev/inode/path、目标 SHA 和 boot ID 一致；5 次采样窗口 minor/major fault delta 均 0。实际内存读数和开销见 [PILOT_STATS.json](PILOT_STATS.json)、[逐轮派生 CSV](pilot-memory-raw.csv)、[汇总 CSV](pilot-memory-summary.csv)。完整原始 smaps 和身份文件留在本地 `local-pilot/`；[哈希清单](LOCAL_RAW_SHA256.txt)绑定其 27 个文件。本轮退出后 SDB UID 为原来的 **5001**，部署前后身份对比无差异，无本轮遗留测试进程。

## 最小可观察效应与正式 A/B 边界

本机页大小 4 KiB，单个映射 RSS 或 Private Dirty 的一页变化可在页级读数中显现；共享页 PSS 可能被多个进程分摊，不能用 4 KiB 直接作为其检测阈值。当前固定 PID/libc 的 5 次 PSS 范围仅 1 KiB，不能外推至 Chromium、LWE 或整系统。已有 G0 同 boot 三次稳定 cohort 的 System PSS 范围 **579 KiB**、Private Dirty 范围 **592 KiB**；仅是探索噪声参考，不是统计最小可检测效应。匹配镜像业务状态、共享映射进程数和多 boot 波动尚未测得，正式 MDE **UNKNOWN**。

RELR 优先读受影响文件的映射 PSS/RSS、加载 CPU 与缺页；Safe ICF 优先读代码映射 RSS/PSS及 `.data.rel.ro` 相关页面和 Private Dirty。System PSS 保留辅助指标。**当前 Chromium ELF 在既有三镜像 SHA 相同且没有 RELR，不能据此假设 Chromium 会出现 RELR 内存收益。** geocoding、LWE common、nsjail 在 G0 Idle 未映射，正式 A/B 必须加入实际业务加载。测量计时与内存采样分开，不因系统级指标波动无限增加次数。

## 当前门禁

| 项目 | 状态 | 原因 |
|---|---|---|
| 当前镜像只读采样与 SDB 恢复 | PASS | 11 次短时样本；UID 5001→0→5001；同 boot/ELF 身份 |
| 匹配 Baseline/RELR/ICF 镜像 A/B | BLOCKED | Unified Baseline 发布和镜像身份冻结尚待完成，设备部署另需授权 |
| 业务 READY/DONE、加载性能与功能 oracle | BLOCKED | 本轮未启动业务或候选镜像；脚本只接受外部业务屏障 |
| 正式 No-Regression | NOT_TESTED | 无匹配真机 A/B，尚无正式效应/功效证据 |

保留原 [G0 报告](../../../system_runtime_memory_hotspots/g0/run_20261203_root/REPORT.md)和 [geocoding Pilot](../../../relr_device_pilot/REPORT.md) 不变。此次试跑不声明任何 RELR/ICF 内存收益。
