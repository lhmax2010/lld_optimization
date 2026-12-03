# v0.2 冻结证据与离线重放

冻结检查使用原 Timing/Memory 批次和已有静态、真机产物。没有重新编译、链接、采集或板测。

| 证据 | 来源与变换 |
|---|---|
| Timing / Memory 原件 | 受控保存的各批 RAW、Preflight、Oracle、Cleanup 和测量计划。原件 SHA256 逐文件记录。 |
| 合并 RAW | 按原行序先 Timing 后 Memory，加入 `measurement_pass`。Timing 原格式无 `memory_probe`，公开表以 `NOT_APPLICABLE` 补列。576 行全部保留。 |
| 重建 RAW | 从公开表按批拆分，去掉来源列与 Timing 补列后可重建两份 RAW，SHA256 与两份受控原件分别一致。 |
| 脱敏与合并 JSON | 只公开白名单字段。设备镜像标识保留 SHA256，路径与私有日志不导出。Preflight/Oracle/设计按批组装，校准、早期清理和结束后扫描从既有公开 Cleanup 补录。生成的 RAW 与四份 JSON 已逐字节对照原公开归档。 |
| 历史源码与二进制 | 历史 launcher 和计时 ELF 直接读取保留文件，核对原部署回执。Git 源码哈希由可取回的快照追溯，和执行时未记录的源码哈希分别标记。 |

RAW 的 `loaded_sha256` 保留历史列名，值来自部署 manifest。每次运行直接核验的是加载路径和 Build ID，部署文件完整 SHA256 在批次前后核对。 `total_cpu_us` 由公开 RAW 的 User+System 按行相加，只出现在派生统计。内存是 n=3 的暖态 `smaps` 观测。冷态仅指目标 codec DSO 与输入文件。 [证据组装哈希](evidence/EVIDENCE_ASSEMBLY.json) · [合并脚本](assemble_evidence.py)

| 执行材料 | 审计结果 |
|---|---|
| Timing `device.py` | `HISTORICAL_SOURCE_UNAVAILABLE`。两批原始 schema 和记录行为可区分 Timing 与 Memory，保留目录和 Git 历史没有 Timing 中间版原件。其执行时源码 SHA256 保持缺失。 |
| Timing `device_launch.c` 与 `device_metrics.h` | Git 快照分别定位至 `166f6bd` 和 `958e56a`。保留 ELF 的 fork 引用、Build ID 及 pathname VMA 格式与该版本行为一致。 |
| Memory `device.py`、`device_launch.c`、`device_metrics.h` | Git 快照 `166f6bd` 与 Memory-only 设计、`memory_probe` schema 和 ELF 的 device/inode 格式一致。两批 launcher ELF 的 SHA256 与 Build ID 相同。 |
| 主机 `generate.py` | 真实布局对照使用 `958e56a` 对应的生成器。保留的两份相同生成回执与该归档一致。`166f6bd` 的 CLI 是之后的单名单入口。 |

源码记录同时列出 Git blob、源码 SHA256、可用的历史产物 SHA256 和执行时源码哈希状态。 [逐文件来源](evidence/HISTORICAL_SOURCE_PROVENANCE.json)

## 组装与复算

从仓库根执行。变量 `TIMING`、`MEMORY` 分别指向保留的原始批次目录，`Orderfile/freeze-replay` 是新输出目录。

~~~bash
scope=Orderfile/workflow/strategy
python3 -B "$scope/assemble_evidence.py" --timing "$TIMING" --memory "$MEMORY" \
  --revisions "$scope/evidence/device-observation-revisions.json" \
  --cleanup-supplement "$scope/evidence/DEVICE_CLEANUP.json" --out Orderfile/freeze-replay
python3 -B "$scope/device_stats.py" --raw Orderfile/freeze-replay/REAL_DEVICE_RAW_RESULTS.tsv \
  --out Orderfile/freeze-replay/REAL_DEVICE_COMPARISON.tsv \
  --frequency-out Orderfile/freeze-replay/CPU_FREQUENCY_SENSITIVITY.tsv
python3 -B "$scope/check.py"
~~~

原 1,200 次 bootstrap 统计按原字节归档。统计修订使用固定种子 20,000 次配对重抽样，对非平局计时配对另做双侧精确符号检验。AUD 暖态 E1 对 A1 区间从 [−3.39%, −0.14%] 变为 [−3.39%, +0.29%]，结论改为 INCONCLUSIVE。符号检验与区间不一致的边缘项单列。独立按块重配对复算 1,260 个统计行，原 1,179 行的样本量和点估计均一致，新增 81 个 Total CPU 统计行。 [原统计](evidence/REAL_DEVICE_COMPARISON.bootstrap1200.tsv) · [修订统计](REAL_DEVICE_COMPARISON.tsv) · [频率筛查](CPU_FREQUENCY_SENSITIVITY.tsv)
