# FFmpeg CDSort Phase 3.1 L3 实机 A/B 执行准备

2026-12-02。L2 独立评审已验收 `PASS_WITH_OPEN_ISSUES`。**L3 准入建议为 `CONDITIONAL GO`。当前完成主机侧准备。** 正式 A/B 需要另行批准并指定一台 ARMv7l 设备，完成运行闭包、解码 oracle、计时探针、PMU 和回退预检。当前设备在线、可预约状态和本次 PMU 能力为 `UNKNOWN`。本轮核验现有链接实物，并用已安装的主机工具生成公开夹具的参考校验值。 [L2 报告](PHASE3_1_REPORT.md) · [L2 比较 TSV](FFMPEG_CDSORT_COMPARISON.tsv)

## 1. 冻结的部署输入和回退

两组沿用 L2 原件，均为 `libavcodec.so.62`、ELF32 little-endian ARM EABI5 softfp、Thumb-2。每组归档三次链接的 ELF 已重新计算 SHA256，组内一致。两组的唯一有意差异是 CDSort OFF/ON。正式实验沿用下表原件字节。

| 组 | L2 实物标识 | 字节 | GNU Build ID | SHA256 |
|---|---|---:|---|---|
| A · R-A1 · OFF | `evidence/links/R-A1/r1/result.elf` | 23,422,660 | `9d619e93c73f382f526b1ba153cdb5095dcd080a` | `6676d6ca20920307293c4f14985867e6a8d7cfbcd6acf028905db17ad2412120` |
| B · R-A2 · ON | `evidence/links/R-A2/r1/result.elf` | 23,422,724 | `7aa9121102477a7eb55c96b6dd4fa8928e6792e1` | `814c26881519145d30d99e0699f41920c07b7a57fbd9eb779866a6895aa8d8b9` |

[OFF 哈希](evidence/links/R-A1/r1/hashes.json) · [ON 哈希](evidence/links/R-A2/r1/hashes.json) · [静态 ABI 对照](evidence/audit/abi-contract-match.json)

| 依赖 | 预检要求 |
|---|---|
| `libavutil.so.60` | A/B 使用同一份 L2 固定依赖。其 Build ID 为 `02832e3156a3fc0f3b8c5f3db3967d1de5ff4470`，SHA256 为 `49b20f4281062f1ec3d9b825321976b26ebbb47026a69fe826f568c8295c4966`，本轮已重算一致。 |
| `libm.so.6`、`libgcc_s.so.1`、`libpthread.so.0`、`libc.so.6`、`ld-linux.so.3` | L2 参考 sysroot 中的文件均已复核原始清单哈希，`libavutil` 的直接依赖也闭合在上述集合。目标使用自身同版且满足版本符号的系统运行库，两组必须相同，预检记录实测 Build ID、SHA256 和解析路径。若目标系统库与 L2 参考 SHA 不同，保留记录并在同一系统上核验符号版本和加载。 |
| 解码运行闭包 | 冻结 GStreamer 启动器、`avdec_h264` 对应的 gst-libav 插件、`qtdemux`/`h264parse`、sink、实际被映射的其他 FFmpeg DSO、插件 registry、辅助进程和环境。确认插件动态加载本次两个 DSO，且其余部署文件、symlink 和依赖内容相同。设备上最终加载清单仍待核查。 |

[冻结链接输入](evidence/g0/link-input-lock.json) · [ABI 与版本符号](THUNK_AND_SIZE_ANALYSIS.md)

获准后使用两个隔离的私有 variant 目录，各自用相同 SONAME 链接、权限、挂载及依赖解析规则。每次只由实验启动器选择 A 或 B。预检及每次测量核对实际进程映射的文件、inode、Build ID 和装载集。保留系统原始组件与实验前的启动态收据。技术或正确性失败时停止该实验的进程，实验内切回 A 并复核加载与 oracle；退出时撤除本次隔离部署，恢复已获准改变的运行设置，并核对系统原始组件的启动。演练加载或回退需目标负责人另行批准。

## 2. 设备、输入与 oracle

**设备候选。** 既有 ARMv7l 记录中的 Raspberry Pi 4 曾支持硬件 cycles，正式旧归档含 `task-clock`、`cycles`、`instructions`，以及频率、温度和电压告警来源。该记录仅用于选择预检对象。目标 ARM/Thumb ABI、内核、板卡身份、权限及当前事件支持需要在选定设备上重新核验。公开归档以通用机型和事件名标识设备。

| 输入 | 已有证据 | L3 用法 |
|---|---|---|
| T1 · Big Buck Bunny 720p H.264 | 已登记训练；现有 60 s 文件 SHA 与原登记匹配。参考 I420 1280×720、30 fps、1,800 帧、2,488,320,000 B。 | 训练内首帧、长片稳态和每帧 cycles。 |
| R1 · Tears of Steel 720p、R2 · Sintel 1080p | 两份现有文件 SHA 与原登记匹配；历史分别为测试与次级测试。历史已观察过两者，ToS 也曾用于试跑。 | 回归。逐片按原登记的裁剪、输出 caps 和参考 digest 核对，Sintel 的历史缩放条件仅在回归层复用。 |
| H1 · FATE `CABASTBR3_Sony_B.jsv` | 公开 H.264 Main、352×288 YUV420P，PPS 的 `entropy_coding_mode_flag=1`。文件 443,324 B，SHA256 `b2da637b6447340e8a63764bee20a49c255e2b59a9520ce45a303a5402752177`。文件不在已核对的历史训练、回归和试跑输入清单中。 | 独立 held-out 的 CABAC 正确性及首帧实验。只有 25 帧，稳态用独立 warm batch，结论按短流 CABAC 诊断披露。 |

输入规程由批准文件保管原始训练和回归资产及哈希。正式登记冻结 H1 与 T1/R1/R2 的不同角色。若获得其他训练记录且发现 H1 曾用于训练或调参，正式 H1 更换需在采集前重新登记。若要把短流诊断外推到真实长片 held-out，需要另一份与训练、试跑独立且经授权的长片，当前状态 `UNKNOWN`。 [FATE 样本目录](https://fate-suite.ffmpeg.org/h264-conformance/) · [FFmpeg 8.0.1 测试定义](https://github.com/FFmpeg/FFmpeg/blob/n8.0.1/tests/fate/h264.mak)

H1 可复核 oracle 已冻结。现有主机 FFmpeg 6.1.1 单线程软件解码，25 帧 framecrc 的数据行与 FFmpeg 8.0.1 FATE 参考逐行相同。逐帧按有效像素区紧凑拼接 Y、U、V 平面，移除 stride padding，按显示顺序拼成 I420。每帧 152,064 B，合计 3,801,600 B。首帧 SHA256 为 `a81f288831a8f975e949d717d8bf8d75134184804e49be08e2071ff79cd0bcc5`，全帧有效字节 SHA256 为 `785309af8601d278741a2fe1d347250b069bccc4515e9569723ef4d60f959c69`。H1 以 raw H.264 接入 `h264parse ! avdec_h264`，T1/R1/R2 经 MP4 demux，均固定软件解码、线程数和格式。正式前后每个变体都要通过全帧 oracle；计时记录逐轮核对首帧编号、输出帧数、退出状态和实际加载身份。 [FFmpeg 8.0.1 FATE 参考](https://github.com/FFmpeg/FFmpeg/blob/n8.0.1/tests/ref/fate/h264-conformance-cabastbr3_sony_b)

## 3. 测量矩阵

| 层及分组 | 指标 | 口径 |
|---|---|---|
| T1/H1，cold 与 warm 分层 | 首个正确解码帧时间 | 同一设备单调时钟，`t0` 在启动器创建新解码进程之前，`t1` 在第一张 decoder 输出 I420 frame 到达固定 probe 时立刻打点。计时路径只写定长 marker；帧 digest 在独立 oracle 与计时停止后核验。先证明已有工具能读出同一时钟域的可靠 marker。whole-process wall 单列。 |
| T1 与 R1/R2 warm；H1 独立诊断 | 稳态解码、帧率、CPU 时间 | 固定输入、输出帧数、软件 decoder、单 worker 和 `sync=false`。以 `(t_last - t_first)/(N-1)` 计算 ns/frame，报告 FPS、wall、user/system CPU 与 task-clock。H1 预试用获准的现成 harness 在同一进程中按相同 EOS/reset 规则重复，固定到每批至少 3 s、最多 256 遍；每批记作一个观测。没有合格的重复模式时只做 H1 首帧和功能。 |
| 同一软件负载，独立计数批次 | cycles、instructions、I-cache、iTLB | 预检使用 `perf list`、PMU sysfs 和未来非计时试跑证实实际事件映射。核心组 `cycles:u,instructions:u`，固定 task scope 并保留子线程继承。按正确帧数归一化。Cache/TLB 分小组测实际 L1I refill/miss 和 iTLB refill/miss，若支持 access，再报告 miss rate；无 access 时只报告每千条指令 miss。保存原事件、user/kernel filter、`time_enabled/time_running`、raw 与 scaled counts。running 比例至少 98%。若预试不足，在正式登记前重排事件组；正式阶段不改变收集组。未支持或权限不足标 `UNKNOWN`。 |
| T1/H1，cold/warm 分层 | Major/minor faults、code RSS、进程组 PSS | 用任务级 perf 的 `major-faults,minor-faults` 或进程结束收据，分首帧窗口与全程，明示只能观测全程的情况。RSS 从 `smaps` 中按实际映射身份汇总 libavcodec 可执行文件映射，粒度到 VMA，不能隔出单独 .text 时沿用代码映射口径。进程组按不同进程的 `smaps_rollup` 汇总 PSS，以首帧和固定输出序号的专用观测轮取样；短流可用相同停驻点并排除出计时。 |

Cold 使用新进程及经验证的目标 DSO/输入文件冷页状态，公共运行库缓存处于固定口径；warm 使用新进程和对本组相同对象的预热。锁定 ASLR 策略、插件 registry、文件系统和输入大小。没有对称页驻留证据时标作 `UNVERIFIED_COLD`，该层只作描述。缓存验证和 `smaps` 观察安排在独立预试、验收或观测轮。 [Linux perf stat](https://github.com/torvalds/linux/blob/v6.12/tools/perf/Documentation/perf-stat.txt) · [Linux proc 接口](https://github.com/torvalds/linux/blob/v6.12/Documentation/filesystems/proc.rst)

## 4. 最高权重 CABAC 边的独立判读

`ff_h264_decode_mb_cabac → get_cabac_noinline` 权重 324，占有效总权重 1,306 的 24.8%。L2 的中点代理距离为 20,516→63,236 B。主机侧复读原始对象的 42 条对应 `R_ARM_THM_CALL`，按 Map 及最终 ELF Thumb-2 BL 指令验证，两组 42/42 均直接命中原函数。使用 Thumb PC 基址 `P+4`，每处绝对位移的最小值/最大值由 **8,338–40,810 B** 增至 **42,942–75,414 B**。两个节的固定合计为 41,224 B，静态 VA 和文件页均由 11/2 增至 12/3（4 KiB/64 KiB）。符号粒度、真实执行热区及缓存冲突仍需设备数据。 [逐边数据](evidence/audit/weighted-edges.tsv) · [ARM 归因方法](THUNK_AND_SIZE_ANALYSIS.md)

H1 CABAC 负载和 T1 分别报告 cycles/frame、ns/frame、instructions/frame、L1I/iTLB misses。若获准采样，用独立的暖态配对 `perf record`、Build ID 和映射偏移将 IP 归到两个函数及各自页面，保存采样周期、丢样与实际有效样本；只有目标明确支持的调用链或分支采样才用于 callsite 归因。IP 样本不可充当直接边次数。若 H1 或 T1 的已批准 cycles/frame 或 ns/frame 护栏失败，保留 OFF，即使全图或启动改善。若这些指标变化而 PMU/采样不足，原因写为 `UNKNOWN`。其他 CDSort 变动仍有共同影响，单边因果需要未来另立反事实对照。

## 5. 温控、统计和放行

1. **预检。** 设备负责人批准设备、权限及隔离部署，核对实际装载集和缓存策略，演练回退。启动器、输入、oracle、线程亲和性、governor、频率、机型、内核、散热、环境、PMU 事件及原始结果目录随实验冻结。运行前通过 T1、R1/R2 和 H1 解码检查。确认首帧 marker、计数范围与两组配置一致。
2. **温控。** 优先复用历史可达设置，拟定起跑温度 ≤60 °C、等待目标 ≤58 °C、对内温差 ≤2 °C。按设备负责人同意的更低门限优先，最高温度达到 80 °C 或出现电压/降频告警立即停。记录温控/频率时间线。固定一颗已核验核心和同一 governor，以成对有效频率差 0.5% 作预警。若任一轮发生热限制、后台干扰、映射错误或采集故障，整对排除并保留原始收据；同一技术故障至多整对重试一次。排除或技术失败超过计划对数 20% 停止，性能差异本身不作为剔除理由。
3. **配对和估计。** 冷/暖、输入、指标采集模式各自成层。先做 6 对不纳入正式分析的 pilot，用配对 log 比标准差选择 12–24 对的固定样本量与时限；若预定精度无法在上限达到，正式结论保留不确定。每层用锁定种子生成等量 AB/BA，并固定缓存复位及等待。每对用 `log(ON/OFF)`，报告几何均值相对变化、CI、原始中位数和逐对序列。对 faults 的零分母改报绝对配对差。CI 在同一 input/mode 内对整对重采样，固定种子、10,000 次。主要首帧收益在 T1/H1 cold 两层使用同时 95% 区间；预注册 Bonferroni 两层各取双侧 97.5% 区间。其余区间按各自护栏判读。
4. **拟定验收线。** 正式前由负责人批准或调整，封存后固定。正确性及 ABI/映射错误为零。至少一个主要 cold 首帧层的同时区间上界 ≤−1%。T1/H1 首帧的各 cold/warm 层以及已登记的 T1/R1/R2 稳态 ns/frame 与 cycles/frame 的非劣上界 ≤+1%；H1 warm batch 同一线适用；若无法完成合格的 batch，CABAC 稳态护栏保持 UNKNOWN，结果仅供探索。R1/R2 若样本只做冒烟，其非劣证据为 `UNKNOWN`，不能据此做正式晋升。进程组 PSS、代码 RSS 的非劣容差拟定为基线的 2% 和 1 MiB 中的较大者。major faults 采用绝对配对差，拟定上界 +1 次/进程，minor faults 拟定为 +10 次和基线 2% 中较大者。I-cache/iTLB 是诊断指标，单列缺失及证据限制。无合格区间、运行权限或硬件计数，保留 `INCONCLUSIVE` 或 `UNKNOWN`。非劣失败保持 OFF。
5. **归档和准入。** 保存本次私有输入收据、逐对顺序、原始时间戳、oracle、PMU、温度、载入核验、统计脚本和回退证明。公开归档收录可发布的派生结果、必要的哈希和实验说明。当前建议只在授权和预检通过后安排 FFmpeg L3；本轮未接触设备、未部署、未在 ARM 上执行 ELF、未重新构建。 [公开归档范围](../../PUBLIC_ARCHIVE.md)
