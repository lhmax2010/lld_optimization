# Codex 任务批次 2026-12-11：运行时内存（PM：Claude Code）

**背景（用户 2026-12-10 决定）：** 到目前为止的结果几乎都是静态体积；后续阶段要优化**运行时内存**（PSS、Private Dirty、常驻代码页）。本批先做两件事：
- 用已有的真机数据，把运行时内存拆清楚，并找出与 LLVM/LLD 相关的部分；
- 准备好本周可以快速完成的真机验证。

共同约束沿用 [CODEX_TASKS_2026-12-10.md](CODEX_TASKS_2026-12-10.md)。另外，**公开仓库中不得写入任何设备地址、端口或序列号**，统一用 `<device>` 代替。

## RT1（P0，离线，不连接设备，限时 2 小时）运行时内存拆分与 LLVM/LLD 杠杆映射

**输入（全部是已有数据）：**
- 12-03 Idle 快照：`experiments/system_runtime_memory_hotspots/g0/run_20261203_root/`，以及本地保存的逐 PID 原始数据；
- RELR 真机 A/B：`quickbuild_image_validation/matched_baseline_1247737/device_relr_1245047`、`device_baseline*`；
- geocoding 私有目录 Pilot：`experiments/relr_device_pilot/`；
- D7 的 rootfs 静态数据：已解开的 rootfs 和逐 ELF 记录。

1. **Idle 内存拆分：** 把稳定进程 cohort 的总 PSS（约 270 MB）拆成以下几类：
   - ELF 文件映射中的 Shared Clean（代码和只读数据）；
   - ELF 文件映射中的 Private Dirty（重定位写入的页、`.data`、`.bss`、GOT）；
   - 匿名内存（heap、stack）；
   - 其他文件和 GPU/驱动映射。

   给出每类的总量和占比。PM 粗算：Top 30 ELF 的 PSS 合计约 78 MB，其中 Private Dirty 约 16.8 MB，需要核实。
2. **ELF Private Dirty 来源归因：** 对 Private Dirty 最多的 Top 20 ELF，与静态数据对照：重定位目标页数、`.data.rel.ro`/`.got`/`.data`/`.bss` 的大小。把每个 ELF 归为"重定位导致 / `.data`+`.bss` / 无法判定"三类之一，并给出依据。重点看：
   - `libchromium-impl.so`（Private Dirty 5.8 MB，933,184 个相对重定位）；
   - `libcrypto.so.3`（2.5 MB）；
   - `libstdc++`（45 个进程共 1.18 MB）；
   - `libc.so.6`（54 个进程）。

   设备镜像与 1247737 的哈希不一致时，必须标明，不能直接套用静态数据。
3. **已有真机 A/B 的整理：** 把 RELR 镜像 A/B 已经测到的运行时差异整理成一张表，例如 Idle cohort PSS −3,288 KiB（−1.53%）、Shared Clean −6,256 KiB。同时写明混杂因素，比如测试后重启、显示状态变化。给出一个可信度判定：可用、仅供参考或不可用。
4. **杠杆映射表：** 列出每类运行时内存可以用哪些 LLVM/LLD 方法降低，并按真机测到的 KiB 排序，例如：
   - 减少重定位目标页：可见性、relative vtables、把需要重定位的数据集中放置；
   - 减少常驻代码页：ICF、共享 helper、Hot/Cold 拆分；
   - 不在 LLD 范围内、属于其他团队的项目（例如 Orderfile）只标注，不展开。
5. **产出：** `experiments/runtime_memory_levers_2026_12_11/REPORT.md`，以及脚本和汇总 CSV。所有真机数字都必须注明来源快照和设备镜像身份。

## RT2（需要用户授权，只能用 RPi4 `.26`，不刷机，不改系统）真机快速验证

> **2026-12-10：板子暂不可用，RT2 暂停，不得执行。**

**本节须等用户明确授权设备和测试时间窗口后才能执行。** 只在私有目录 `/opt/usr/home/owner/media/<run>/` 下操作，不替换任何系统库；任何异常立即停止并恢复。

- **RT2a（约 15 分钟）helper 调用开销微基准：** 编译一个只做 32 位和 64 位整数除法循环的小程序，分三种方式：
  - 静态 helper（原生默认）；
  - 通过 `libgcc_s` 共享调用（D6 方式）；
  - 32 位除法使用硬件除法（`-mhwdiv=thumb`）。

  在 RPi4 上交替运行，每种 10 次，报告每次除法的纳秒数和进程 PSS。这一项直接回答 D6 的主要风险：通过 PLT 调用变慢了多少。
- **RT2b（约 30 分钟，D6b 的 RPM 完成后）GStreamer 私有目录 A/B：** 用 Baseline 与共享 helper 两套 RPM payload，运行和 QEMU 冒烟相同的音频转换管线，交替各 10 次。采集：进程 PSS、Private Dirty、目标库映射的 RSS、墙钟时间，以及输出哈希。
- **RT2c（可选，约 10 分钟）：** 如果 `.26` 能取得 root 调试权限，用现有 `capture.py` 做一次 3 轮只读 Idle 快照，核对 `.26` 当前镜像的运行时热点是否与 12-03 的数据一致。
