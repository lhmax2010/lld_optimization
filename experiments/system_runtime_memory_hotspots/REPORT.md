# Session B：系统运行时内存热点与 LLVM 优化机会

**G0 2026-12-03 最新状态：PASS（当前镜像 Idle 热点采集）。** 已获授权使用 `.13` 设备现有 SDB root 调试能力，完成三轮只读 `/proc` 快照并恢复 `owner` 权限。稳定 51 进程 cohort 的 PSS 为 270,157/270,484/270,736 KiB；实测 ELF/进程 TOP 30 见[新报告](g0/run_20261203_root/REPORT.md)。这不是匹配 RELR/ICF 镜像 A/B。下面的 BLOCKED 段落保留历史准入结果。

**G0 2026-12-03 更新：仍为 BLOCKED，阻断原因由连接失败变为跨进程 `/proc` 读取权限不足。** 授权的 `.13` 已确认是 Tizen headed ARMv7l RPi4，当前 SDB `owner` 无法读取 PID 1 的 `smaps_rollup`/`maps`；完整系统快照仍为 0。见 [新准入报告](g0/run_20261203/REPORT.md)。以下 2026-12-02 连接失败描述和离线候选排序按当时证据保留，不作当前设备状态。

**G0 准入更新（2026-12-02）：BLOCKED。** 已授权的 `192.168.108.13:26101` 无法连接，SDB 只列出身份未核对的 `192.168.108.26:26101`。本轮设备 `/proc` 快照数为 0，系统级 TOP 30 和三个基于真实数据的 Toolchain 实验推荐均未生成。详见 [G0 准入报告](g0/REPORT.md)。下文仅为前次离线研究，不作为本轮实测结果。

日期：2026-12-02。**全系统实测热点暂为 BLOCKED**：现有 RPi4 证据仅覆盖 geocoding 私有加载测试，每侧 10 个独立进程，没有系统所有 PID 的同窗 smaps 或共享库映射进程数。本轮已完成真机 Pilot 复用、静态 ELF 关联、前 10 候选排序和 Session C/D 交接。未连接设备、未运行 ARM 程序、未修改 LLD/镜像/系统。

## 已有真机证据能回答什么

[系统热点表](SYSTEM_MEMORY_HOTSPOTS.md) 给出 Pilot 实测：geocoding Baseline→Candidate 的测试进程 PSS 8,354→5,378 KiB（−2,976 KiB），目标文件映射 PSS 4,576→1,600 KiB，目标文件 Private Dirty 1,524→1,524 KiB，测试进程 Shared Clean 1,176→1,176 KiB、SwapPss 0→0 KiB，目标可执行映射 RSS 8→8 KiB。这是私有库、热文件缓存加载场景；每轮只有一个独立测试 worker，不能代表正式应用的映射人数或 System PSS。原始 20 行与 PID/starttime、VMA inode 和执行映射 RSS 提取结果在 [pilot-geocoding-memory.csv](pilot-geocoding-memory.csv)。

对**全系统**的 System PSS、Private Dirty、Shared Clean、`.text` RSS、SwapPss 和实际共享库映射 PID 数，全部标 `UNKNOWN/BLOCKED`。没有把 ELF 文件字节、理论页数或单进程 Pilot 乘以进程数。只读设备采集需要本轮明确授权及空闲测试窗口；当前仍待确认。

## 静态关联与排序

[前 10 候选清单](OPTIMIZATION_CANDIDATES.md) 使用相同 20261120 headed ARMv7l 镜像的路径、包版本、SHA、ELF `.text`、`.rodata`、`.dynsym`、`.dynstr`、动态重定位、可写文件页和目标页，与 [原始 ELF Inventory](../../reports/elf-inventory.csv) 按路径关联；逐项数据保存在 [top10-candidates.csv](top10-candidates.csv)。这是一份**下一步测量/构建优先级**，不是实测系统内存排名。Chromium、LWE、gRPC 在代码、只读或动态元数据方面突出；libcrypto、PipeWire、geocoding 等的可写文件页几乎都已含相对重定位目标，通用目标页聚类价值低。已有独立节级分析把 geocoding/LWE/nsjail 的理想聚类上界收紧到 2/1/1 页，见 [前次报告](../runtime_memory_optimization/REPORT.md)。

排序可用技术边界：代码/只读数据方向需证明实际 `.text`/rodata RSS 或 PSS 后，再考虑目标级编译器尺寸选项；动态符号/DSO 依赖方向需保留 ABI 和隐式加载语义；RELR/GC/ICF 方向优先核对既有覆盖与包级结果。当前没有证据把这些 ELF 的文件大小转换成系统 PSS、Private Dirty 或 SwapPss 潜在收益。也没有充分理由修改 PT_LOAD/RELRO Writer 布局。

## 跨 Session 交接

[Session D 交接](SESSION_D_HANDOFF.md)：优先分析 gRPC 的动态符号、符号型重定位和 DSO 依赖；旧镜像 `.dynsym` 398,224 B、`.dynstr` 3,592,789 B，并有 15,222 个 ABS32、13,504 个 JUMP_SLOT、2,832 个 GLOB_DAT。需先查消费者、符号版本、构造函数/插件与符号覆盖风险。本轮**不做 Bsymbolic 实验**。

[Session C 交接](SESSION_C_HANDOFF.md)：复用 geocoding/LWE 已完成的 RELR 结果，核查 libcrypto、Flutter engine、CoreCLR、PipeWire、systemd 的相同版本 Guarded RELR 覆盖和实际链接命令。旧镜像 Chromium 已用 RELR，后续不同快照出现差异，不能混算。GC/ICF 仅对实际缺口做边际分析。

Chromium COW 后续只接收 Orderfile Session 产生的**同版本 Link Map**；当前没有该 map，因此不重编译 Chromium，也不另立布局 Patch。

## 下一步准入

1. 等待明确的设备只读采集授权和空闲窗口；窗口前不连接设备。采集方法和 PID 复用、映射身份、缺失字段、非原子快照处理写在 [系统热点表](SYSTEM_MEMORY_HOTSPOTS.md)。
2. 采到系统 PID 数据后，先按相同 boot/session 计算全系统覆盖度和 System PSS，再按 ELF inode/hash 统计映射 PID 数、可执行 VMA RSS、Shared Clean 与每进程 Private Dirty。只有采集完整且身份一致，才将静态排序改为真实热点排序。
3. 对排名靠前且真实映射的目标，建立功能/安全不回退的单包实验；不因文件体积大就全局启用优化。

新增证据仅位于 `experiments/system_runtime_memory_hotspots/`。本轮无新真机性能或系统内存优化收益。
