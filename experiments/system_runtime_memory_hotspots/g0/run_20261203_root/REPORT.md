# G0：现有 SDB root 调试模式下的 RPi4 Idle 内存热点

**采集 PASS；静态 ELF 精确身份关联 PARTIAL；产品级 A/B NOT_TESTED。** 2026-12-03（America/Los_Angeles）只访问获授权设备 `192.168.108.13:26101`。设备仍为此前核对的 RPi4 ARMv7l headed 镜像（`tizen-unified-toolchain_20261127.023012_tizen-headed-armv7l`），boot ID `46298d35-aacf-49b9-a90d-a3affd9710e2`。本轮没有刷机、重启、替换库或更改系统安全策略。

## 准入、采集与权限恢复

采集前 `sdb shell id` 为 `uid=5001(owner)`。`sdb root on` 返回 `Switched to 'root' account mode`；随后 `id` 为 `uid=0(root)`，PID 1 的 `smaps_rollup` 和 `maps` 可读。采集器只在宿主 workspace 写文件，从设备读取 `/proc/meminfo`、`/proc/swaps`，以及每个数字 PID 的 `stat`、`status`、`maps`、`smaps`、`smaps_rollup`、`exe`。未访问其他设备。

三次预检间隔 5 秒：1 分钟 load 为 **0.42、0.38、0.43**，每次 runnable 为 1，MemAvailable 为 7,656,364、7,656,124、7,662,976 KiB；可见进程表未发现已知实验进程标记。随后三轮快照间隔 8 秒。快照内 load 为 **0.40、0.75、1.00**；采集自身可能抬升负载，故这些是稳定业务 Idle 下的只读采样，不是零开销测量。每轮用时 18.895、14.936、14.699 秒，压缩原始数据大小 704,926、705,299、708,851 B。原始数据及完整 `ps` 留在本地目录，公开提交仅包含聚合和 SHA-256 清单。

采集器的 `finally` 路径执行 `sdb root off`，返回 `Switched to 'sdk user' account mode`。采集器内及结束后单独执行的 `id -u` 均为 **5001**；[restore.json](restore.json)保留原始恢复结果。没有残留 root 调试会话。

## 采样完整性与系统汇总

以 PID + `/proc/<pid>/stat` starttime 防止 PID 复用；对照 `maps` 与 `smaps` 映射列表，并保留读取失败。`smaps_rollup` 用于进程总量，逐映射 `smaps` 用于文件汇总。逐 VMA 的整数 KiB PSS 与 rollup 在累积前取整，三轮共有 158 个有效进程读取，差额中位数 15 KiB、最大 182 KiB；解析器允许不超过每 VMA 1 KiB 的取整差，超出者才按非原子快照剔除。没有发生此类剔除。文件 PSS 为逐映射整数 KiB 总和，与进程 rollup 总和不能强制相等。

| 快照（UTC） | `/proc` PID | 有效用户态 PID | 内核/无映射 | 消失/读取失败 | 进程 PSS KiB | Private Dirty KiB | Shared Clean KiB | 可执行映射 RSS KiB | SwapPss KiB | MemAvailable KiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 (09:14:45) | 203 | 52 | 148 | 3 | 270,424 | 169,964 | 232,264 | 271,012 | 644 | 7,662,088 |
| 2 (09:15:12) | 207 | 52 | 152 | 3 | 270,775 | 170,144 | 232,268 | 271,012 | 644 | 7,655,268 |
| 3 (09:15:35) | 207 | 54 | 152 | 1 | 271,441 | 170,872 | 234,088 | 272,708 | 644 | 7,653,880 |

固定 51 个 PID/starttime 的交集 cohort：PSS **270,157 → 270,484 → 270,736 KiB**；Private Dirty **169,780 → 169,956 → 170,372 KiB**；代码映射 RSS 三次均 **270,004 KiB**。这些短时间变化是本次描述性波动，不能当成已校准的设备 A/B 噪声或统计阈值。`/proc/swaps` 三轮均为 zram0 使用 768 KiB；其与进程 SwapPss 644 KiB 是不同口径。

PSS 按每个进程的比例份额求和，没有把共享页按映射进程数重复算入系统 PSS。**Shared Clean 与代码 RSS 则是各进程映射的总和，会重复计入被多个进程共享的物理页**；这里的“代码 RSS”是具有执行权限的 VMA 的 RSS 代理，不能精确拆成 ELF `.text` 页。进程 PSS 也不等于整机所有物理内存，内核、页缓存等另计。

## 实测 ELF 热点

[ELF TOP 30](elf-hotspots-top30.csv)以三次均存在的同设备号/inode/路径映射的 PSS 中位数排序；[进程 TOP 30](process-hotspots-top30.csv)仅列三轮同 PID/starttime 的稳定进程。单位均为 KiB。下表只列前 10 个映射 ELF 路径。

| 排名 | ELF | PSS | Private Dirty | Shared Clean | 代码 RSS | 进程数 | 旧 Inventory 身份 |
|---:|---|---:|---:|---:|---:|---:|---|
| 1 | Chromium `libchromium-impl.so` | 21,840 | 5,808 | 0 | 6,940 | 1 | SHA 匹配三张旧镜像 |
| 2 | homescreen `libapp.so` | 7,380 | 4 | 16 | 3,440 | 1 | `owner` 模式读文件被拒，原因未单独确认，哈希 UNKNOWN |
| 3 | Chromium `libv8.so` | 6,892 | 320 | 0 | 4,552 | 1 | SHA 匹配三张旧镜像 |
| 4 | `libcrypto.so.3` | 4,742 | 2,508 | 9,608 | 9,824 | 14 | 路径匹配，SHA 不匹配旧镜像 |
| 5 | homescreen `libflutter_engine.so` | 4,420 | 208 | 0 | 4,212 | 1 | 哈希 UNKNOWN |
| 6 | Chromium `libnode.so` | 3,944 | 172 | 0 | 848 | 1 | SHA 匹配三张旧镜像 |
| 7 | `libstdc++.so.6.0.33` | 2,549 | 1,180 | 42,088 | 42,180 | 45 | 路径匹配，SHA 不匹配 |
| 8 | CoreCLR `libcoreclr.so` | 2,546 | 84 | 5,460 | 5,080 | 3 | SHA 仅匹配旧 Baseline |
| 9 | `libc.so.6` | 1,919 | 592 | 55,436 | 55,440 | 54 | 路径匹配，SHA 不匹配 |
| 10 | `libdali3-ui-foundation.so` | 1,552 | 48 | 0 | 1,504 | 1 | 路径匹配，SHA 不匹配 |

前三个 Chromium DSO 中，`libchromium-impl.so` 是精确哈希匹配的当前设备文件：旧 Inventory 记载 **933,184 个 R_ARM_RELATIVE**、`.rel.dyn` **7,568,768 B**、`RELR=False`。`libv8.so` 也精确匹配，29,111 个普通相对重定位、`.rel.dyn` 252,896 B、`RELR=False`。这证明**当前 Idle 中被映射的这些文件**保留了大量未打包相对重定位；它不证明 Guarded RELR 的适用条件、实际 linker、可重链性或可获得的 PSS 收益。完整 TOP 30 中只有 **7 个**设备 SHA 与保存的旧 Inventory 精确相同；其余静态节/重定位字段标 `UNKNOWN`，不得把旧文件属性套在当前设备文件上。

进程 PSS 前五为 homescreen `runner` **50,318 KiB**、`wrt-loader` **48,968 KiB**、`SystemUI.dll` **18,390 KiB**、`ise-default-dali` **14,916 KiB**、`enlightenment` **14,185 KiB**。这是当前镜像 Idle，不是匹配镜像 A/B。`libgeocoding.so`、LWE common 和 `nsjail` 在三轮稳定 Idle 文件映射中**均未出现**；它们的 Idle System PSS 边际效应在此工作负载下不可测，必须用相应业务加载场景测量。

## 优化技术的测量优先级

1. **RELR（Session C）**：优先核查 Chromium `libchromium-impl.so` 的最终 linker/Guard 排除原因及可重链性，再在匹配镜像业务场景测其文件映射 PSS/RSS、loader CPU、缺页。其现有 Idle PSS 21,840 KiB 与 933,184 条未打包相对重定位使它成为高价值测量对象，但不预设收益。V8 次之。现有 libgeocoding/LWE common/nsjail 在 Idle 未加载，应在各自业务/安全测试中测。
2. **Safe ICF（Session C）**：优先考察当前实际运行的 Chromium、Flutter/homescreen 和共享 `libstdc++` 的可执行映射驻留；其中只有前者等少数文件有精确静态哈希，ICF 折叠或可重链性尚须实际链接证据。单独测 `.data.rel.ro` 相关目标页和 Private Dirty；不能用 `.text` 缩小直接宣称 System PSS 降低。LWE common 在此 Idle 未加载。
3. **DSO 裁剪（Session D）**：`libstdc++`（45 进程）、`libc`（54）、`libgio`（41）、`libcrypto.so.3`（14）展示广泛映射或较高 Private Dirty；优先查消费者、`DT_NEEDED`/`dlopen`、构造函数和符号依赖，确认是否真有冗余。Shared Clean 汇总是多进程暴露量，不是可直接省掉的物理页。
4. **Visibility（Session D）**：精确匹配的 V8 `.dynsym` 349,584 B、`.dynstr` 1,635,429 B；Chromium impl 分别为 84,208/206,401 B。先查导出 ABI、插件与符号查找，做同版本小范围 A/B；动态符号字节不能直接换算为 PSS。当前 `libcrypto`/`libstdc++` 的旧 Inventory 动态符号数据未精确匹配，需重新核实。

上述顺序是**测量/调查优先级**，不是收益排序。没有修改 LLVM、启动 QuickBuild 或连接其他设备。

## 可复核证据与范围

`capture.py` 为有界采集器（3 轮，每轮 180 秒上限，8 秒间隔，`finally` 恢复 developer mode）；`analyze.py` 解析完整 cohort、PID 复用、映射漂移与字段缺失；`enrich.py` 用设备 SHA 校验旧 Inventory 关联。[aggregate.json](aggregate.json)、两个 TOP 30 CSV、[SHA256-MANIFEST.json](SHA256-MANIFEST.json)和本报告可公开复核。原始三轮 `.txt.gz`、完整进程/映射 CSV、设备文件哈希/所有者原始输出及 `preflight-ps.local.txt` **仅保存在当前 workspace**，其哈希载于清单，不推送 GitHub。

实际关键命令：

```bash
sdb -s 192.168.108.13:26101 shell id
sdb -s 192.168.108.13:26101 root on
sdb -s 192.168.108.13:26101 shell id
sdb -s 192.168.108.13:26101 shell head -n 4 /proc/1/smaps_rollup
sdb -s 192.168.108.13:26101 shell head -n 3 /proc/1/maps
python3 -B experiments/system_runtime_memory_hotspots/g0/run_20261203_root/capture.py
python3 -B experiments/system_runtime_memory_hotspots/g0/run_20261203_root/analyze.py
python3 -B experiments/system_runtime_memory_hotspots/g0/run_20261203_root/enrich.py
sdb -s 192.168.108.13:26101 shell id -u
```

`capture.py` 内部实际远端命令及所有原始快照均保留于本地。若在另一会话复现，必须先单独确认设备空闲与已授权 root 调试模式；本轮已经恢复 `owner` 状态。
