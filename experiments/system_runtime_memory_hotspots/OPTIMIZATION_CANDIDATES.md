# 前 10 个 ELF：静态内存机会排序

**2026-12-03 最新实测排序：** 当前 `.13` 设备 Idle 的 [ELF TOP 30](g0/run_20261203_root/elf-hotspots-top30.csv)已产生。Chromium impl（21,840 KiB PSS，精确 SHA，933,184 条未打包相对重定位）优先供 RELR 可重链/Guard 核查；V8、`libcrypto.so.3`、homescreen/Flutter 及多进程共享库依次按实测成本调查。完整方法见[新 G0 报告](g0/run_20261203_root/REPORT.md)。下方旧 TOP 10 仅为 20261120 镜像静态排序，历史 BLOCKED 状态已解除；没有镜像 A/B 收益结论。

**2026-12-03 最新状态：仍为静态排序。** `.13` 当前可连接，但跨进程 `smaps_rollup`/`maps` 读取被拒绝，G0 完整快照 0；未生成实测 TOP 30。见 [新准入报告](g0/run_20261203/REPORT.md)。以下 2026-12-02 的连接状态仅作历史记录。

**G0 更新（2026-12-02）**：未获得全系统快照，以下仍为旧镜像静态 TOP 10；基于真实内存的 TOP 30 排序 BLOCKED，不新增虚构排名。证据见 [G0 准入报告](g0/REPORT.md)。

这是**静态调查优先级**，不是已测系统 PSS 排名。唯一真机样本是 geocoding 私有加载 Pilot。完整数值、包版本和 SHA-256 见 [top10-candidates.csv](top10-candidates.csv)。所有目标当前真实业务映射进程数均 **UNKNOWN**。排序综合代码/只读数据、动态元数据、重定位目标页、已知可重链性和业务覆盖面；不按 ELF 文件大小单排。

| # | ELF / 成本证据（20261120 镜像） | 可考虑的成熟技术及收益边界 |
|---:|---|---|
| 1 | Chromium impl：`.text` 79.95 MB、`.rodata` 13.42 MB；1,133 相对目标页/1,143 可写文件页；已有 RELR。 | 优先确认实际 Chromium 进程数、代码与只读页 RSS/PSS。可考虑目标级编译器代码尺寸/可见性方案，但重编译成本高；COW 布局仅等待其他 Session 的**同版本** Link Map，不能用 318 页字节密度上界当收益。 |
| 2 | LWE common：`.text` 6.43 MB、`.rodata` 575 KB；1.27 MB 动态重定位、163 目标页/166 可写文件页。 | RELR 包级实验已有，交 Session C 复用；业务/设备映射数据未知，不能把包级收益当系统 PSS。进一步代码/只读页优化需 UI/JS/媒体功能回归。 |
| 3 | gRPC：`.text` 3.42 MB、`.rodata` 1.98 MB、`.dynsym` 398 KB、`.dynstr` 3.59 MB；约 30.3 万 B 动态重定位，27/46 目标/可写文件页。 | Session D 优先筛选版本化导出、C++ inline/template 可见性、DSO 依赖及 `-Bsymbolic-non-weak-functions` 的 ABI 风险；本轮**不做 Bsymbolic A/B**。动态表的文件页上界不能直接当 PSS。 |
| 4 | libcrypto.so.3：`.text` 1.36 MB、`.rodata` 486 KB、动态重定位 181 KB；57/57 目标/可写文件页。 | Session C 可筛选 RELR 适用性，需版本/安全消费者兼容。COW 目标页已近满，布局节省上界未知且很可能低。 |
| 5 | Chromium libv8.so：`.text` 13.24 MB、`.dynstr` 1.26 MB；已 RELR，43/60 目标/可写文件页。 | Session D 先做导出和依赖静态筛选；Chromium/JS 插桩与插件风险高，运行时收益需真实映射次数及热页证据。 |
| 6 | libcoreclr.so：`.text` 3.62 MB、168 KB 动态重定位、47/50 目标/可写文件页。 | Session C 核查可重链性、RELR；JIT/托管运行时兼容和 loader ABI 为门槛。实际进程数 UNKNOWN。 |
| 7 | homescreen Flutter engine：`.text` 7.54 MB、`.rodata` 1.58 MB、287 KB 动态重定位、52/52 目标/可写文件页。 | 关键 UI 进程，可考察代码/只读页驻留；Session C 核查 RELR 及源码身份。启动路径风险高，需设备功能回归。 |
| 8 | PipeWire：`.text` 323 KB、77 KB 动态重定位、36/36 目标/可写文件页。 | Session C 核查 RELR/已构建状态；音频服务和插件的实时性与功能边界必须先确认。 |
| 9 | libgeocoding：`.rodata` 2.06 MB、3.10 MB 动态重定位、381/381 目标/可写文件页；私有 Pilot 已测 PSS/Dirty。 | RELR 已有真机加载证据；继续测正式业务进程中是否真正驻留。目标页聚类最多 2 页的节级理想上界，不立新布局 Patch。 |
| 10 | systemd 主程序：`.text` 528 KB、`.rodata` 289 KB、52 KB 动态重定位、37/39 目标/可写文件页。 | 启动关键程序。Session C 只做已有构建日志/RELR 静态核查；不因少量页潜力冒启动兼容风险。 |

代码页、只读页及符号/重定位元数据主要是**文件支持的 clean 页**；多个进程映射时 PSS 按共享关系分摊。重定位目标页和运行时可写数据可能成为每进程 Private Dirty；`--gc-sections`/ICF/可见性/RELR 的收益边界由实际构建输入、loader 和消费者约束决定。所有未测项不得填具体设备收益。
