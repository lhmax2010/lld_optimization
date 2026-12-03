# Session B：LLVM/LLD 内存与轻量化研究阶段性收敛

日期：2026-12-03。**阶段结论：保留已有 BP、COW/Layout、Guarded GC 与 Machine Outliner 证据及可回滚候选，停止本 Session 的参数扩大、通用布局补丁和新构建。当前没有可归因的系统级 PSS、Private Dirty、镜像体积或产品性能收益声明。** 后续由统一产品验证使用匹配镜像、业务工作负载与目标设备测量。

**G0 后续准入更新：** 授权的 `.13` 已连通，但当前 SDB `owner` 无权读取系统 PID 的 `smaps_rollup`/`maps`，完整快照仍为 0；见 [2026-12-03 准入报告](system_runtime_memory_hotspots/g0/run_20261203/REPORT.md)。Guarded GC 在 Session B 结案；BP、Outliner、COW 不扩大。RPM 实际载荷压缩器为 xz `5T`，**所有 zstd-19 补测任务撤销**，不以其作为 Outliner/BP 放行条件。

本文件只汇总已完成报告；没有重新链接、构建、连接设备、修改 LLVM/LLD、GBS 配置、Gerrit Change 或生产镜像。下表各行的 Baseline、输入、压缩和验证层级不同，**不能相加，也不能构成四项组合的 A/B 结果**。

| 方向 | 已证实结果 | 未验证边界 | Session B 决策 |
| --- | --- | --- | --- |
| [BP Compression Sort](bp_compression_sort/REPORT.md) | LLD 22.1.8 原生 `--bp-compression-sort` 默认 `none`；LWE common 的 `both` 在固定链接输入和统一 strip 下，ELF −32,076 B（−0.3183%）、单 ELF xz-5 −131,560 B、**受控重打包探针 RPM −130,340 B（−3.7665%）**。LWE 链接墙钟中位数 0.80→1.78 s，peak RSS 中位数 914,384→1,055,100 KiB（每模式 n=3）。 | 探针 RPM 不是 GBS 发布 RPM；LWE function/both 的 thunk unwind 严格比较 **FAIL**；真实业务、设备内存/性能及当前 RELR 组合均未验证。nsjail 收益很小。 | 保留数据与原生参数方案；**不全局开启、不扩大实验或启动 QuickBuild**。未来若产品侧继续，先消除 unwind 风险并验证真实包和设备。 |
| [COW / RELRO / PT_LOAD 布局](runtime_memory_optimization/REPORT.md) | 基于现有完整 Link Map，相对重定位目标页的节粒度**乐观可减上界**：libgeocoding 2 页、LWE common 1 页、nsjail 1 页，均按 4 KiB 页计算。页对齐/虚拟地址空洞不等于驻留内存。 | 2/1/1 页不是实际 PSS 或 Private Dirty 节省；Chromium 缺同版本 Link Map 和真实多进程映射；系统级热点采集未完成。 | **结束通用 COW 聚类与 RELRO/PT_LOAD Writer 布局补丁研究**。不降低 RELRO、NOW、W^X；暂不执行 Bsymbolic 实验。 |
| [Guarded GC Sections](gc_sections_quickbuild_failure/1246354/armv7l_validation/REPORT.md) | QuickBuild 1246354 的 ARMv7l 子任务 1246358 **1,006/1,006 包成功**，发布的 ARMv7l LLVM RPM VCS 含 Guarded GC 提交。五包 39 个配对 ELF 仅形成有限静态观察；参考与候选 Base 快照不同。 | headed ARMv7l 镜像、checksum 和 rootfs 未发布；guard 实际命中的最终链接数、镜像覆盖及收益 **UNKNOWN/BLOCKED**。AArch64 enlightenment 在 `%check` 的 1,617 项中有一项 trace 断言失败；新增 ARM32 默认 GC 路径不直接作用于该目标，精确时序原因仍 UNKNOWN。 | **保留现有 Patch，不修改 Gerrit、不重启 GC QuickBuild**。AArch64 问题交 CI/组件 owner；只有同输入对照和可核验 headed 镜像到位，才进行镜像级归因。 |
| [Machine Outliner：LWE common](arm_machine_outliner/REPORT.md) | 完整 Baseline/Candidate RPM 构建成功；只加目标级 `-moutline`。`.text` **−4.97%**，剥离后 ELF **−2.89%**，但匹配构建的主 RPM **+79,904 B（+2.31%）**。PT_LOAD 完全映射文件容量静态减少 **71 个 4 KiB 页**。静态 ABI/安全及隔离 QEMU loader smoke 通过。 | 71 页是映射容量，**不是实测 PSS**。新增 **83,376 个 outlined helper 分支/调用点**；`.ARM.exidx`/`.ARM.extab` 增大，EHABI 异常传播、真实业务、热点性能和设备内存未验证。 | 保留 [三行目标级 Candidate diff](arm_machine_outliner/candidate.diff) 和完整 A/B 证据，便于回滚；**不全局启用、不扩展 gRPC、不启动 QuickBuild、不新增实验**。主 RPM 负优化已触发本轮停止条件。 |

## 已验证范围与停止条件

1. **BP**：压缩收益只适用于相同输入的目标级链接与受控探针；严格 thunk unwind 检查 FAIL 仍保留。若无法证明正常及异步栈展开、业务兼容、真实 RPM 净收益和资源预算，停止产品集成。BP 的链接 RSS/时间是构建成本，不是运行时内存；本轮不继续扩大 BP 实验。
2. **COW/Layout**：三份完整 Map 的节级空间已经收窄至每进程最多 2/1/1 页的理想上界。缺同版本 Map 或真实映射 PID、PSS/Private Dirty 数据时，不编写通用 Writer Patch；即使补齐证据，若边界仍≤2页/进程或落入设备噪声，停止。原有安全段与 RELRO 不作为交换条件。
3. **Guarded GC**：ARMv7l 包成功只证明包链和 LLVM RPM 身份；跨 Base 的五包数字不得归因于 GC。没有可核验的 headed 镜像、严格匹配 Baseline、最终链接 argv/覆盖清单或 AArch64 CI 结论，就停止镜像收益和兼容性放行；不通过跳过 `%check` 或全局关 GC 掩盖问题。
4. **Machine Outliner**：主 RPM 增大 2.31% 已满足停止扩大条件。QEMU 加载成功不替代 EHABI 异常/回溯与 UI、JS、网络、媒体、插件业务测试；新增调用点的热点成本和实测 PSS 都是 UNKNOWN。此 Candidate 只作为可复核、可回滚的目标级研究结果。

## 统一产品验证移交

统一验证若继续，应先冻结**相同源码、Base/Unified 仓库、LLVM/LLD 二进制、构建宏、RPM/镜像压缩和 headed 配置**，分别建立单变量 Baseline/Candidate，再检查 ABI、安全、异常展开、实际构建覆盖及完整功能。设备侧按同一 boot/session 记录 System PSS、Private Dirty、Shared Clean、SwapPss、代码 RSS、启动/业务时延、崩溃与 OOM，并保留逐轮原始数据。静态页数、目标 ELF 字节和探针 RPM 不得替代这些测量。

现有 G0 系统 `/proc` 采集[准入报告](system_runtime_memory_hotspots/g0/REPORT.md)为 **BLOCKED**：获授权设备 `192.168.108.13:26101` 当时不可连接，身份未核对的 `192.168.108.26:26101` 未被接入；系统快照数为 0。因此目前没有真实系统热点 TOP 30，也没有基于全系统实测的新增内存收益。后续统一产品验证需在设备身份、空闲窗口和采集边界重新满足后开展；本 Session 不替其执行。

### 证据索引与可复核数据

- BP：[原报告](bp_compression_sort/REPORT.md)、[体积 CSV](bp_compression_sort/results/sizes.csv)、[资源 CSV](bp_compression_sort/results/resources.csv)、[unwind 检查](bp_compression_sort/results/unwind-checks.json)。报告所述 3 GiB 本地原始链接材料仍在现有 workspace，未复制入 Git。
- COW/Layout：[原报告](runtime_memory_optimization/REPORT.md)、[节粒度界限](runtime_memory_optimization/section-granularity-bounds.json)、[源码依据](runtime_memory_optimization/SOURCE_EVIDENCE.md)。
- Guarded GC：[目标架构产物报告](gc_sections_quickbuild_failure/1246354/armv7l_validation/REPORT.md)、[AArch64 收敛报告](gc_sections_quickbuild_failure/1246354/convergence/REPORT.md)及既存补丁和 RPM 对照。因快照不匹配，不把五包差额作优化收益。
- Outliner：[完整 A/B 报告](arm_machine_outliner/REPORT.md)、[RPM 对比](arm_machine_outliner/rootless/rpm_analysis/paired-package-sizes.csv)、[修改 diff](arm_machine_outliner/candidate.diff)及 [证据哈希](arm_machine_outliner/EVIDENCE_SHA256.json)。

**下一状态：等待统一产品验证。** Session B 不再新开参数组合、包/镜像构建或设备测试；任何后续产品收益必须由对应的匹配 A/B 与真实设备数据单独证明。
