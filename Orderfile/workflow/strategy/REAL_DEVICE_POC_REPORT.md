# RPi4 ARMv7l Software-only 性能 PoC

测试 A1/A2/E0/E1/G1/S1 六组。设备为 Raspberry Pi 4 Model B、Tizen ARMv7l、4 KiB OS 页。普通用户下四个硬件 PMU 事件均返回 ENOENT，软件 task-clock 和主次页错误可用。Cycles、Instructions、L1I、iTLB 和 IPC 为 `UNSUPPORTED`，正式硬件 A/B 继续 HOLD。 [设备预检](evidence/DEVICE_PREFLIGHT.json)

## 准入与试验口径

- 计时和内存两批各运行 AUD、SVA、CABAC 与 1,200 帧长视频的独立逐像素 oracle。每个场景同输入、同单线程参数，I420 整流哈希与参考逐字节一致。每批六组共 24 次独立校验、**8,052 帧**。长视频由固定 `testsrc2` 生成，采用主机和 ARM QEMU 一致的参考数据，只用于稳态和内存验证。 [真机 oracle](evidence/DEVICE_ORACLE.json)
- 首次验证发现 loader 选中了系统 codec，身份门禁在计时前停止。显式指定隔离库路径后，每次运行核对实际加载路径和映射 Build ID。部署前后核对完整文件哈希。RAW 的 `loaded_sha256` 是 manifest 期望 SHA256。 [复现方法](DEVICE_REPLAY.md) · [数据口径](EVIDENCE_PROVENANCE.md)
- 426 个有效计时样本包含 36 个 pilot，探索分析使用 **390 个**（360 个 STARTUP、30 个 STEADY）。每个场景和缓存条件内对六组初始洗牌，后续块循环移位，第 7 块起反转顺序。AUD/SVA/CABAC 各 10 个冷态和 10 个暖态块，长视频各组 5 个暖态稳态样本。子进程从 exec 前计时，CPU 和页错误从该子进程起算。mincore 证实目标 codec DSO 和输入文件零驻留页或全驻留。冷态口径只覆盖这两个文件，内核、公共库和系统缓存维持原态。 [测量设计](evidence/device-design.json) · [原始数据](REAL_DEVICE_RAW_RESULTS.tsv)

## 首帧及页错误

受控文件冷态，单位为 ms。每格为 10 次中位数，括号内为同块相对 A1 的百分比变化中位数。

| 变体 | AUD | SVA | CABAC 留出 |
|---|---:|---:|---:|
| A1 | 83.37 | 82.19 | 137.70 |
| A2 | 85.42（+2.83%） | 83.99（+2.61%） | 140.25（+2.08%） |
| E0 | 60.87（−26.61%） | 60.59（−25.73%） | 107.67（−21.88%） |
| E1 | 59.02（−28.33%） | 58.70（−28.52%） | 106.09（−22.95%） |
| G1 | 59.12（−28.37%） | 58.36（−28.37%） | 103.37（−24.73%） |
| S1 | 58.85（−28.30%） | 59.76（−28.27%） | 119.08（−13.49%） |

E1 相对 A1 的三项冷态均为 10/10 块更快，各项双侧符号检验 `p=0.00195`。E0 已取得大部分冷态收益。E1 较 E0 在 SVA 的配对中位数再降低 3.96%，区间不跨零，符号检验仍未分出方向（8/10 块更快，`p=0.10938`）。G1 相对 E1 的三项冷态区间均跨零。S1 相对 E1 在唯一 CABAC 留出样本的冷态首帧增加 **12.70%**，探索区间 **[+9.81%, +16.61%]**，9/10 块更慢（`p=0.02148`）。 [统计结果](REAL_DEVICE_COMPARISON.tsv)

暖态 E1 相对 A1 的配对中位数为 AUD **−1.71%**、SVA **−1.29%**、CABAC **−0.56%**。以 20,000 次重抽样复算，AUD 95% 区间为 **[−3.39%, +0.29%]**，由原先不跨零改为 **INCONCLUSIVE**；CABAC 同样不确定。SVA 区间仍不跨零，保留为单场景探索结果。 [更新的统计结果](REAL_DEVICE_COMPARISON.tsv) · [原 1,200 次统计](evidence/REAL_DEVICE_COMPARISON.bootstrap1200.tsv)

E1 冷态进程 major faults 中位数在 AUD/SVA/CABAC 从 A1 的 **21/20/21** 降至 **12/12/15**。暖长视频 A1 与 E1 的 major faults 均为 0，minor faults 中位数分别为 1,325 和 1,304。页错误为进程口径。 [原始数据](REAL_DEVICE_RAW_RESULTS.tsv)

## 1,200 帧稳态

每组五个独立解码，FPS 由首末帧间的 1,199 个间隔计算。E1 与 A1 的未配对 FPS 中位数为 3,051.97 和 3,044.99，配对中位数变化为 **−0.12%**。按每次运行先加总 User+System CPU，E1 与 A1 的 Total CPU 中位数为 **407.958 和 407.985 ms**，配对中位数变化 **+0.06%**。User/System 分项保留在原始数据与统计表中。五对仅描述，稳态赢家为 `INCONCLUSIVE`。 [逐指标配对](REAL_DEVICE_COMPARISON.tsv)

## 频率敏感性

CPU 亲和性固定为 CPU 3，schedutil 下频率未锁定。计时温度约 36.0–39.4 °C。180 次目标文件冷态起始频率为 0.7–1.5 GHz，中位数 1.1 GHz，起始频率与首帧时间的汇总 Pearson `r=0.051`。只保留同块且起始频率相等的配对，E1 相对 A1 的 AUD/SVA/CABAC 冷态变化仍分别为 **−26.14% / −27.01% / −25.27%**，但只剩 **2 / 4 / 3 对**。暖态 AUD 的两个同频配对中位数转为 **+0.42%**。该筛查只用起始频率快照，运行中 DVFS 仍可能影响计时。 [敏感性数据](CPU_FREQUENCY_SENSITIVITY.tsv)

## 驻留与清理

首帧／末帧独立采样，各配对 **n=3，仅作描述**。E1 暖态首帧 DSO r-x RSS 中位数相对 A1 在 AUD/SVA/CABAC/长视频分别变化 **−96 / −112 / −92 / −88 KiB**，进程 PSS 变化为 **−100 / −116 / −96 / −92 KiB**。CABAC 末帧 E1/G1 的 DSO r-x RSS 均为 **340 KiB**，A1 为 **440 KiB**，S1 为 **364 KiB**。统计范围为可执行文件 VMA，映射页受内核 fault-around 影响，保持与静态函数页、进程缺页分别解读。 [内存原值和统计](REAL_DEVICE_COMPARISON.tsv)

计时侧初次用路径匹配的 6 个内存样本保持 INVALID。用 VMA 设备号与 inode 重新独立采集，144 个内存样本通过。有效数据合计 **570 行**，另有 **6 行**无效内存样本。旧校准在 exec 边界复用了缓存准备进程，CPU 与 faults 会包含准备动作，其原始值单列。设备临时目录已清理，残留任务为 0，governor、内核、ASLR、perf 权限和系统库哈希前后一致。 [原始值](REAL_DEVICE_RAW_RESULTS.tsv) · [异常与校准](evidence/device-observation-revisions.json) · [清理回执](evidence/DEVICE_CLEANUP.json)

单板 Software-only PoC 的冷态启动和驻留结果支持保留 E1（`ffmpeg.order` + CDSort）。bootstrap 区间和符号检验均为探索结果，未作多重比较校正。稳态仍为 INCONCLUSIVE，硬件事件机制未判定。 [统计变更与证据](EVIDENCE_PROVENANCE.md)
