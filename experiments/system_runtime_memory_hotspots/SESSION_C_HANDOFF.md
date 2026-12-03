# Session C：GC / ICF / RELR 静态候选交接

**G0 实测交接（2026-12-03）：** [当前 RPi4 Idle 报告](g0/run_20261203_root/REPORT.md)和 [ELF TOP 30](g0/run_20261203_root/elf-hotspots-top30.csv)已发布。Chromium impl 在设备上 PSS 21,840 KiB、代码映射 RSS 6,940 KiB、Private Dirty 5,808 KiB；设备 SHA 精确匹配旧 Inventory，933,184 条 R_ARM_RELATIVE、7,568,768 B `.rel.dyn`，未用 RELR。先查实际 linker/Guard/可重链性，再测目标映射 PSS/RSS、加载 CPU/缺页。V8（PSS 6,892 KiB，29,111 条相对重定位）次之。ICF 优先看当前运行的 Chromium/Flutter 代码驻留与 `.data.rel.ro`，但后者和大部分文件缺精确 Inventory 哈希；不能预设收益。libgeocoding、LWE common、nsjail 在三轮 Idle 未映射，需业务加载场景；Guarded GC 仍结案。下面的 BLOCKED 描述是权限解除前历史状态。

**G0 2026-12-03 状态：BLOCKED。** 授权 RPi4 `.13` 已连通并确认 headed ARMv7l 镜像，但 `owner` 无权读系统进程 `smaps_rollup`/`maps`。没有新增全系统 PSS、代码 RSS 或映射进程数，以下 RELR/ICF 候选仍仅按原静态证据排序；见[新准入证据](g0/run_20261203/REPORT.md)。Guarded GC 本轮结案，不提出新 GC 实验。

数据来源：`top10-candidates.csv` 和原始 `reports/elf-inventory.csv`（20261120 headed ARMv7l）。这不是新的系统内存实测。

- RELR/装载元数据优先复用既有实验：LWE common、libgeocoding 已有包级静态结果；geocoding 另有私有进程真机 PSS -2,976 KiB、目标库 Private Dirty 0 变化。不要再次把它们列为未做实验。
- 新候选核查：libcrypto.so.3（181,312 B 动态重定位，22,493 个旧镜像 R_ARM_RELATIVE）、Flutter engine（286,536 B、35,342 个）、libcoreclr.so（168,480 B、20,535 个）、PipeWire（77,280 B、9,302 个）、systemd（51,552 B、4,708 个）。先核 Guarded RELR 的**同版本**产物是否已覆盖，不把不同 QuickBuild 快照的差额归因于优化。
- GC/ICF 只在实际最终链接命令缺口且有可重链输入的包做边际分析；不要依据 ELF 大小假设未启用。优先保护 systemd/Flutter/音频启动功能和 ABI。
- Chromium impl 的 20261120 版本已 RELR；之后不同快照中未启用 RELR，原因需用实际构建日志、包版本和选项核查。其 COW Map 将复用 Orderfile Session 后续同版本产物，Session B 不重编译。
- 尚缺目标设备当前进程映射数、System PSS、Shared Clean/Private Dirty，不能推导系统内存收益。
