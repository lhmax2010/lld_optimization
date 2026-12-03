# RPi4 ARMv7l Software-only 性能 PoC

测试 A1/A2/E0/E1/G1/S1 六组。设备为 Raspberry Pi 4 Model B、Tizen ARMv7l、4 KiB OS 页。普通用户下四个硬件 PMU 事件均返回 ENOENT，软件 task-clock 和主次页错误可用。Cycles、Instructions、L1I、iTLB 和 IPC 为 `UNSUPPORTED`，正式硬件 A/B 继续 HOLD。 [设备预检](evidence/DEVICE_PREFLIGHT.json)

## 准入与试验口径

- 计时和内存两批各运行 AUD、SVA、CABAC 与 1,200 帧长视频的独立逐像素 oracle。每个场景同输入、同单线程参数，I420 整流哈希与参考逐字节一致。每批六组共 24 次独立校验、**8,052 帧**。长视频由固定 `testsrc2` 生成，采用主机和 ARM QEMU 一致的参考数据，只用于稳态和内存验证。 [真机 oracle](evidence/DEVICE_ORACLE.json)
- 先用普通启动方式验证装载，发现 loader 选中了系统 codec，门禁在计时前停止。改用独立目录的 `LD_LIBRARY_PATH` 及 Tizen loader 的显式 `--library-path` 后，各变体实际路径与映射 Build ID 一致。每次部署前后核对完整文件哈希。 [复现方法](DEVICE_REPLAY.md)
- AUD 和 CABAC pilot 各 3 块，每块六组。探索性计时对 AUD/SVA/CABAC 各 10 个冷态块与 10 个暖态块，长视频各组 5 个暖态稳态样本。计时和功能校验分开。真实子进程从 exec 前计时，CPU 和页错误从该子进程起算。每次 mincore 证实 codec 和输入文件为零驻留页或全驻留；内核、公共库和系统缓存维持设备原态。计时观测的温度约 36.0–39.4 °C，CPU 保持原 schedutil，记录频率和负载。 [测量设计](evidence/device-design.json) · [原始数据](REAL_DEVICE_RAW_RESULTS.tsv)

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

E0 产生了大部分冷态收益。E1 较 E0 在 SVA 的成对中位数再降低 3.96%，AUD 和 CABAC 的探索区间跨零。G1 相对 E1 的三项冷态区间均跨零。S1 相对 E1 在 CABAC 留出中冷态首帧增加 **12.70%**，探索 95% 区间 **[+9.81%, +16.61%]**。暖态 E1 相对 A1 的成对中位数在 AUD/SVA/CABAC 分别为 **−1.71% / −1.29% / −0.56%**，CABAC 区间跨零。首帧、初始化和 CPU 指标的完整中位数、均值、IQR、极值及配对区间见 TSV。 [统计结果](REAL_DEVICE_COMPARISON.tsv)

E1 冷态进程 major faults 中位数在 AUD/SVA/CABAC 从 A1 的 **21/20/21** 降至 **12/12/15**。暖长视频 A1 与 E1 的 major faults 均为 0，minor faults 中位数分别为 1,325 和 1,304。页错误为进程口径。 [原始数据](REAL_DEVICE_RAW_RESULTS.tsv)

## 1,200 帧稳态

每组五个独立解码，FPS 由首末帧之间的 1,199 个间隔计算。E1 有最高未配对 FPS 中位数 3,051.97，A1 为 3,044.99。与 A1 同块计算的 E1/G1/S1 FPS 中位数变化分别为 **−0.12% / −0.11% / +0.03%**。E1 和 A1 的用户 CPU 中位数约 396.83 / 396.65 ms，系统 CPU 中位数约 19.86 / 10.12 ms，同块系统 CPU 比值的中位数仅 +0.10%，反映小样本下比较对排序敏感。五对仅描述，稳态赢家为 `INCONCLUSIVE`。 [逐指标配对](REAL_DEVICE_COMPARISON.tsv)

## 驻留与清理

首帧／末帧分别独立采三对。E1 暖态首帧 DSO r-x RSS 中位数相对 A1 在 AUD/SVA/CABAC/长视频分别变化 **−96 / −112 / −92 / −88 KiB**。相同四组的进程 PSS 变化为 **−100 / −116 / −96 / −92 KiB**。CABAC 末帧 E1/G1 的 DSO r-x RSS 均为 **340 KiB**，A1 为 **440 KiB**，S1 为 **364 KiB**。保留 DSO PSS、进程 RSS/PSS、两处时点和全部原始值。测量的范围为实际可执行文件 VMA。 [内存原值和统计](REAL_DEVICE_COMPARISON.tsv)

计时侧初次用路径匹配的 6 个内存样本保持 INVALID。用 VMA 设备号与 inode 重新独立采集，144 个内存样本通过。有效数据合计 **570 行**，另有 **6 行**无效内存样本。旧校准在 exec 边界复用了缓存准备进程，CPU 与 faults 会包含准备动作，其原始值单列。设备临时目录已清理，残留任务为 0，governor、内核、ASLR、perf 权限和系统库哈希前后一致。 [原始值](REAL_DEVICE_RAW_RESULTS.tsv) · [异常与校准](evidence/device-observation-revisions.json) · [清理回执](evidence/DEVICE_CLEANUP.json)

单板 Software-only PoC 的冷态启动和驻留结果支持保留 E1 为综合候选。bootstrap 区间是未作多重比较校正的探索区间。稳态结论仍为 INCONCLUSIVE，硬件事件机制保持未判定。
