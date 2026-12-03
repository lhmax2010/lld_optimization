# LLVM/LLD 22.1.8 运行时内存优化专项

日期：2026-12-02。**结论：现有证据不支持全局修改 LLD 页布局或开发通用 COW 聚类补丁。** 在已有完整 Link Map 的三个 ELF 上，相对重定位目标页的节粒度理想紧排上界仅为 geocoding 2 页、LWE 1 页、nsjail 1 页（4 KiB/页，分别为 8/4/4 KiB 的每进程理论上限，并非实际节省）。一个值得进入包级筛选的原生参数是针对 gRPC 的 `-Bsymbolic-non-weak-functions`，但其运行时内存收益和 interposition 兼容性尚未验证。Chromium 仅进入 Link Map 与设备映射证据采集，暂不改源码。

## 证据与方法

只读复用 [Phase 1 ELF 清单](../../reports/elf-inventory.csv)、[完整 ELF 段/节明细](../../reports/elf-details.json)、[Guarded RELR QuickBuild 候选明细](../guarded_relr_image_validation/1245047/candidate-elf-details.json.gz)、geocoding/LWE/nsjail 已存的 ELF 与 Link Map、[geocoding RPi4 Pilot](../relr_device_pilot/REPORT.md)，以及[第一轮 REVIEW](../../LLVM_LLD_Toolchain_Optimization_REVIEW_2026-12-02.md)和[第二轮 REVIEW](../../LLVM_LLD_Toolchain_Optimization_REVIEW_V2_2026-12-02.md)。本轮未重下镜像、未连接设备、未重链、未开展已有 BP 或 LLD -O2 实验，也未把不同快照混作单变量 A/B。

复现：`PYTHONDONTWRITEBYTECODE=1 python3 experiments/runtime_memory_optimization/analyze.py`；`PYTHONDONTWRITEBYTECODE=1 python3 experiments/runtime_memory_optimization/section_bound.py`。原始输入未改，新结果为 [热点清单](MEMORY_HOTSPOTS.md)、[节粒度计算](section-granularity-bounds.json)、`*-memory-hotspots.csv` 与 `*-summary.json`。源代码摘录见 [SOURCE_EVIDENCE.md](SOURCE_EVIDENCE.md)，实施门槛见 [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)。

### 页数口径

- **虚拟地址空间**：PT_LOAD 的 `p_vaddr/p_memsz` 给出进程映射范围；页间空洞或 64 KiB `p_align` 不等于 64 KiB 物理占用。当前已知目标测试内核使用 4 KiB 页；若目标内核不同，须重算。
- **文件映射与驻留**：PT_LOAD 的 `p_filesz` 给出文件支持的页上界。实际 RSS/PSS 取决于是否触达、其他进程共享、page cache 和回收；本报告的“元数据页”是动态重定位节覆盖的文件页数，**不是实测驻留页**。ELF 节可能共页，统计按每 ELF 页集合去重。
- **COW / Private Dirty**：对可写文件映射中的相对重定位目标执行写入，相关页可能私有化；普通符号型重定位、构造函数和运行时写入也会脏化页。PT_GNU_RELRO 标记的区域通常在完成重定位后改为只读，不会把已私有的页重新变成共享 clean。没有目标页写入追踪时，`target_pages × 4 KiB` 只是潜在 COW 页上界/定位线索，不是已测 Private Dirty，也不能直接加到系统 PSS。
- **理论下界**：先按 `ceil(relative_target_count×4/4096)` 得到极宽松的字节密度下界；再用 Link Map 将目标归入不可拆输入节，按这些节的完整字节数和合成 `.got` 的完整字节数取 `ceil(total/4096)`。它仍允许不现实的跨输出节完美紧排，故“现有目标页数−该下界”依然是**乐观可减上界**。TLS/节内指针/对齐/权限/非相对重定位只会继续收紧。没有 Link Map 的 ELF 不给出节级可实施收益。

## 全镜像与热点

| 同一快照内的静态量 | Phase 1 headed 20261120 | QuickBuild 候选 1245047 |
|---|---:|---:|
| 非 debug 可加载 ELF | 2,914 | 2,836 |
| 4 KiB 映射页计数之和 | 179,099 | 173,665 |
| 可写 PT_LOAD 页计数之和（含匿名零填充） | 25,049 | 24,370 |
| 含相对重定位目标页计数之和 | 9,298 | 9,462 |
| 纯 4 字节密度公式的可减页**宽松上界** | 4,509 | 4,646 |
| `p_align=64 KiB` 的 ELF | 326 | 341 |

两列**来源/包版本/RELR 状态不严格匹配**，数字不能相减推导优化效果；每列也是跨 ELF 求和，不是系统当前驻留页、总 PSS 或全镜像可减页数。两轮 REVIEW 第一轮提及 10,050 个可写文件页；本轮按 PT_LOAD `p_vaddr` 到 `p_vaddr+p_filesz` 的 4 KiB 页集合复算为 10,096，口径或排除条件有 46 页差异，保留该差异而不以 92.5% 作精确全镜像结论。需对照 REVIEW 的原始脚本才能消除差异。

[热点清单](MEMORY_HOTSPOTS.md) 按原镜像列出具体 ELF 的重定位元数据页、目标页、可写文件页及宽松上界。Chromium 原镜像为 1,133 个目标页/1,143 个可写文件页，`libcrypto.so.3` 为 57/57、pipewire 为 36/36、geocoding 为 381/381：仅靠把可写节左右搬动，**无法证明**这些组件可进一步降低 COW。gRPC 是 27/46，且动态符号/字符串表和符号型重定位较大，但尚无相同构建的 Link Map 与实际多进程映射，不能承诺 Private Dirty 改善。常驻/多进程/频繁加载只按组件用途列为候选假设；除 geocoding Pilot 外没有真机进程归属证据。

### 已有 Link Map 的节级界限

| 目标（旧 Baseline） | 相对目标数 | 当前目标页 | 目标所在输入节数 | 目标承载节+GOT 完整字节 | 理想紧排下界页 | 最多可减页/进程 |
|---|---:|---:|---:|---:|---:|---:|
| libgeocoding | 387,286 | 381 | 545 | 1,550,896 | 379 | **2** |
| LWE common | 154,515 | 163 | 3,127 | 659,876 | 162 | **1** |
| nsjail | 8,633 | 33 | 51 | 129,544 | 32 | **1** |

LWE 的 516 个、nsjail 的 19 个目标位于 LLD 合成 `.got`，没有普通输入节记录；按整个 `.got` 的 5,404/156 B 纳入下界，没有当作“免费可移动”目标。geocoding 的其他目标全能在 Link Map 找到。上述界限只针对 **相对重定位目标页**，不代表总体 Private Dirty 的可减量，也不表示调整 linker 后一定能达到。计算未改变 PT_GNU_RELRO 或安全权限。

## 真实设备证据的校准作用

已有 RPi4 geocoding Pilot 每侧 10 次加载后内存样本：测试进程 PSS 8,354→5,378 KiB，目标文件映射 PSS 4,576→1,600 KiB，目标库 Private Dirty 两侧均 1,524 KiB，SwapPss 均 0。主要变化在只读文件映射中的重定位元数据页；**387,286 个目标写入和脏页并未因 RELR 消失**。这说明压缩元数据确能降低一个特定热缓存加载场景的进程 PSS，但不能当作系统空闲 PSS、其他库或多进程收益。Pilot 只测独立私有测试进程，没有业务常驻服务 PSS 或全系统 `smaps_rollup`。

## LLD 能力与排除项

- LLD 22.1.8 已支持 `-Bsymbolic-non-weak-functions`；仅在已知 ABI/interposition 行为的单 DSO 上有实验价值。它可改变内部函数绑定和相关 GOT/PLT/重定位，但导出表不变也不能证明业务 ABI 安全。详细源码位置在 [SOURCE_EVIDENCE.md](SOURCE_EVIDENCE.md)。
- 4 KiB `max-page-size` 已是发行版链接 flag；326 个 64 KiB 对齐 ELF 是继承缺口/非标准构建的线索。64 KiB `p_align` 本身主要影响地址/对齐，不可乘以文件数推算物理页节省。先核实际最终 argv、目标内核支持和同包 A/B，不能全局覆盖。
- `-z relro` 默认开启；`--rosegment` 默认保持权限分段。取消 RELRO、NOW、RO/RX 分段或开启可写可执行段都不作为内存优化方案。
- EXIDX 合并、已有 RELR/GC/ICF、BP、Orderfile 均为既有工作或当前边界外；不重复立项。Thunks/异常展开的变化仍是任何布局实验的回归门槛。
- 通用“重定位目标 COW clustering” Writer 补丁现在没有足够边际证据；已有三份 Map 的界限接近零。Chromium 仍需同一构建的 Map 才能否证/证实其 318 页宽松上界。

## 最多两个后续目标及停止条件

1. **gRPC 目标级原生参数筛选**：按 [实施方案](IMPLEMENTATION_PLAN.md) 恢复可重链输入并做 `-Bsymbolic-non-weak-functions` 单变量包级 A/B；只要跨包/插件符号覆盖或安全属性出问题即停。若符号型动态重定位、PLT/GOT/文件元数据独立页未减少，或者真实设备驻留没有改善，也停。当前状态 **前置输入 UNKNOWN，未执行构建**。
2. **Chromium COW 节级证伪**：先补同一版本 Link Map、输入节和真实映射进程数，再用相同算法计算节级上界。若≤2页/进程或小于重复测量噪声即停；若证据缺失则 BLOCKED，不开发 Writer 补丁。当前状态 **证据采集，源码修改 BLOCKED**。

本轮没有可归因的新增运行时内存收益，也没有对 LLD 源码、系统配置、镜像或设备作任何修改。下一步优先拿到 gRPC 的冻结链接输入和 Chromium 的版本一致 Link Map，再决定是否值得动代码。
