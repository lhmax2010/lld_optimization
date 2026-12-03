# FFmpeg Phase 3 L3 实机 A/B 执行计划

2026-12-03 · Phase 3.3a 更新。**正式实机 A/B 继续 HOLD。** L3.1 停于硬件 PMU 门禁，完成 0/6 对 pilot。E1 独立评审通过后保留三组既有候选与对照，恢复 PMU 后需新的设备授权、预检和 pilot，再单独审批准入。真实首帧、解码速度、cycles/frame、页错误、DSO 代码映射 RSS 和进程组 PSS 仍为 UNKNOWN。 [Phase 3 总结](PHASE3_SUMMARY.md) · [L3.1 记录](PHASE3_L3_PREFLIGHT_REPORT.md) · [PMU 恢复](PMU_RECOVERY_PLAN.md)

| 配对 | 对照 → 候选 | 单一实验变量 | 判读 |
|---|---|---|---|
| 主对照 | R-A2 → R-E1 | CDSort ON 时添加已冻结的 199 条显式名单 | 判定固定启动布局是否降低首帧时间，同时守住稳态、CABAC 和内存门禁。 |
| 次对照 | R-A1 → R-A2 | 无显式名单时打开 CDSort | 判定纯 CDSort 的稳态、启动及 CABAC 表现。可在同一恢复镜像上独立审批。 |

每组配对单独统计。A1→E1 同时改变名单和 CDSort，可作描述。E0 继续作为冻结主机参考。镜像或内核变化后，本计划两个配对均在同一套恢复好的设备软件上运行。

## 1. 冻结的部署输入和回退

三组沿用冻结原件，均为 `libavcodec.so.62`、ELF32 little-endian ARM EABI5 softfp、Thumb-2，来自同一 Release 对象和依赖闭包。既有各三次链接的组内 ELF 哈希一致。未来部署使用下表原件字节。

| 组 | 策略 | 字节 | GNU Build ID | SHA256 |
|---|---|---:|---|---|
| R-A1 | AutoFDO，CDSort OFF | 23,422,660 | `9d619e93c73f382f526b1ba153cdb5095dcd080a` | `6676d6ca20920307293c4f14985867e6a8d7cfbcd6acf028905db17ad2412120` |
| R-A2 | AutoFDO，CDSort ON | 23,422,724 | `7aa9121102477a7eb55c96b6dd4fa8928e6792e1` | `814c26881519145d30d99e0699f41920c07b7a57fbd9eb779866a6895aa8d8b9` |
| R-E1 | AutoFDO，冻结显式名单，CDSort ON | 23,422,660 | `d9679f1d0d9a4cd83c798be5047b8e71275cea62` | `af0d4e64fd126dd5cba75102b34d9a7d382508e1b8b874e1ab8b36ded88457b1` |

[OFF 哈希](evidence/links/R-A1/r1/hashes.json) · [ON 哈希](evidence/links/R-A2/r1/hashes.json) · [三组身份与 ABI 对照](evidence/3.2b2b/size-unwind.json) · [三次链接回执](evidence/3.2b2b/repeatability.json)

| 依赖 | 预检要求 |
|---|---|
| `libavutil.so.60` | 三组使用同一份 L2 固定依赖。其 Build ID 为 `02832e3156a3fc0f3b8c5f3db3967d1de5ff4470`，SHA256 为 `49b20f4281062f1ec3d9b825321976b26ebbb47026a69fe826f568c8295c4966`，原 L3 准备轮已重算一致。 |
| `libm.so.6`、`libgcc_s.so.1`、`libpthread.so.0`、`libc.so.6`、`ld-linux.so.3` | L2 参考 sysroot 中的文件均已复核原始清单哈希，`libavutil` 的直接依赖也闭合在上述集合。目标使用自身同版且满足版本符号的系统运行库，三组须共同锁定，预检记录实测 Build ID、SHA256 和解析路径。若目标系统库与 L2 参考 SHA 不同，保留记录并在同一系统上核验符号版本和加载。 |
| 解码运行闭包 | 冻结 GStreamer 启动器、`avdec_h264` 对应的 gst-libav 插件、`qtdemux`/`h264parse`、sink、实际被映射的其他 FFmpeg DSO、插件 registry、辅助进程和环境。确认插件动态加载该轮指定的 DSO，且其余部署文件、symlink 和依赖内容相同。设备上最终加载清单仍待核查。 |

[冻结链接输入](evidence/g0/link-input-lock.json) · [ABI 与版本符号](THUNK_AND_SIZE_ANALYSIS.md)

获准后用隔离的私有 variant 目录，三组采用相同 SONAME 链接、权限、挂载及依赖解析规则。每轮由同一启动器选择一个 variant。逐轮核对进程实际映射的文件、inode、Build ID、SHA256 和依赖闭包。预先记录设备启动和系统库的原态。主对照失败时先停实验、从 E1 切回 A2，次对照失败时从 A2 切回 A1，随后复验装载和 oracle。退出时清理隔离目录、恢复获准改变的运行状态并核验系统原组件启动。若 A2 自身护栏失败，则只保留 A1 作为实验内回退点。若恢复后的内核、DTB 或模块不兼容，结束整套测量，由设备负责人按预先验证的恢复途径回退获批的整套启动产物，再复验启动、模块和系统组件。回退演练须纳入设备预检。

## PMU 恢复后的准入

1. 设备负责人先批准目标与操作，冻结同一 ARMv7l 设备、镜像、内核 Build ID、DTB、模块及 perf 权限。优先考虑已有 PMU 支持的镜像或设备。若需修当前镜像，既有证据支持由内核负责人单独启用 `CONFIG_ARM_PMUV3`，复核 A72 probe、DTB 和 IRQ；保持已证明可用的 DTB 条件。
2. 在拟用 CPU 及普通实验用户下，核验 A72 驱动绑定和 PMU 事件源；任务级 `cycles:u,instructions:u` 均可打开并返回真实非零计数，`time_running/time_enabled ≥98%`。用独立短探针核对 overflow、有效 IP 与对应 IRQ 增量，缺证据则阻断正式硬件试验。L1I/iTLB 单独验证，缺项标 UNKNOWN。
3. 完成隔离加载与回退、四项功能 oracle、marker、冷暖缓存、频率和温控、RSS/PSS 取样。预检通过后，先为主对照申请 6 对 pilot。若批准次对照，为它独立安排 6 对。既有 failed preflight 和 QEMU 功能结果可作为输入审查记录，不能计入 pilot 样本。Software-only 另行审批，可探索软件指标，正式硬件 A/B 依然 HOLD。

[PMU 恢复判据](PMU_RECOVERY_PLAN.md#2-硬件-pmu-复验和正式-ab-准入) · [失败收据](PHASE3_L3_PREFLIGHT_REPORT.md)

## 2. 设备、输入与 oracle

**设备候选。** 既有 ARMv7l 记录中的 Raspberry Pi 4 曾支持硬件 cycles，正式旧归档含 `task-clock`、`cycles`、`instructions`，以及频率、温度和电压告警来源。该历史记录用于选择预检对象。目标 ARM/Thumb ABI、内核、板卡身份、权限及当前事件支持需要在选定设备上重新核验。公开归档以通用机型和事件名标识设备。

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
| 同一软件负载，独立计数批次 | cycles、instructions、I-cache、iTLB | 预检使用 `perf list`、PMU sysfs 和未来非计时试跑证实实际事件映射。核心组 `cycles:u,instructions:u`，固定 task scope 并保留子线程继承。按正确帧数归一化，标记计数窗口是完整进程还是可验证的稳态窗口。Cache/TLB 分小组测实际 L1I refill/miss 和 iTLB refill/miss，若支持 access，再报告 miss rate；无 access 时只报告每千条指令 miss。保存原事件、user/kernel filter、`time_enabled/time_running`、raw 与 scaled counts。running 比例至少 98%。若预试不足，在正式登记前重排事件组；正式阶段不改变收集组。未支持或权限不足标 `UNKNOWN`。 |
| T1/H1，cold/warm 分层 | Major/minor faults、code RSS、进程组 PSS | 用任务级 perf 的 `major-faults,minor-faults` 或进程结束收据，分首帧窗口与全程，明示只能观测全程的情况。RSS 从 `smaps` 中按实际映射身份汇总 libavcodec 可执行文件映射，粒度到 VMA，不能隔出单独 .text 时沿用代码映射口径。进程组按不同进程的 `smaps_rollup` 汇总 PSS，以首帧和固定输出序号的专用观测轮取样；短流可用相同停驻点并排除出计时。 |

Cold 使用新进程及经验证的目标 DSO/输入文件冷页状态，公共运行库缓存处于固定口径；warm 使用新进程和对本组相同对象的预热。锁定 ASLR 策略、插件 registry、文件系统和输入大小。没有对称页驻留证据时标作 `UNVERIFIED_COLD`，该层只作描述。缓存验证和 `smaps` 观察安排在独立预试、验收或观测轮。 [Linux perf stat](https://github.com/torvalds/linux/blob/v6.12/tools/perf/Documentation/perf-stat.txt) · [Linux proc 接口](https://github.com/torvalds/linux/blob/v6.12/Documentation/filesystems/proc.rst)

## 4. 最高权重 CABAC 边的独立判读

`ff_h264_decode_mb_cabac → get_cabac_noinline` 权重 324，占 1,306 的 24.81%。A1/A2/E1 的双中心距离为 **20,612 / 63,140 / 31,948 B**，节间距为 **0 / 42,528 / 11,336 B**；起点距离为 **41,032 / 42,720 / 11,528 B**。保持三种代理各自的定义。既有 A1→A2 审计还验证 42 个实际 Thumb-2 BL 直接命中，按 Thumb PC 基址 `P+4` 的绝对位移范围由 8,338–40,810 B 增至 42,942–75,414 B。该位移实测范围适用 A1/A2。 [E1 三口径距离](RESIDUAL_CDSORT_ANALYSIS.md#最高权重-cabac-边) · [A1/A2 逐边证据](evidence/audit/weighted-edges.tsv) · [ARM 归因方法](THUNK_AND_SIZE_ANALYSIS.md)

H1 和 T1 的 cycles/frame、ns/frame、instructions/frame、L1I/iTLB 逐配对报告。若获准采样，用独立 warm 配对、Build ID 和映射偏移归因两个 CABAC 函数，保存实际事件、采样周期、丢样与样本量。只有经验证的调用链或分支记录方可用作 callsite 证据。若性能护栏失败，按配对回退；若 PMU 或采样不足，机制原因为 UNKNOWN。精确归因单一调用边仍需另外设计的反事实。 [H1 oracle](evidence/3.2b2b/oracle/oracle-results.json)

## 5. 温控、统计和放行

1. **预检。** 设备负责人批准设备、权限及隔离部署，核对实际装载集和缓存策略，演练回退。启动器、输入、oracle、线程亲和性、governor、频率、机型、内核、散热、环境、PMU 事件及原始结果目录随实验冻结。运行前通过 T1、R1/R2 和 H1 解码检查。确认首帧 marker、计数范围与当前配对配置一致。
2. **温控。** 优先复用历史可达设置，拟定起跑温度 ≤60 °C、等待目标 ≤58 °C、对内温差 ≤2 °C。按设备负责人同意的更低门限优先，最高温度达到 80 °C 或出现电压/降频告警立即停。记录温控/频率时间线。固定一颗已核验核心和同一 governor，以成对有效频率差 0.5% 作预警。若任一轮发生热限制、后台干扰、映射错误或采集故障，整对排除并保留原始收据；同一技术故障至多整对重试一次。排除或技术失败超过计划对数 20% 停止，性能差异本身不作为剔除理由。
3. **配对和估计。** 冷/暖、输入、指标采集模式各自成层。每个获批配对预先冻结 pilot 测量层和顺序，做 6 对独立 pilot，用配对 log 比估计噪声并选择正式各层 12–24 对的固定样本量与时限。估不到所需精度的层保持 INCONCLUSIVE。正式采样需再次批准。每层用锁定种子生成等量 AB/BA，并固定缓存复位及等待。每对用 `log(候选/对照)`，报告几何均值相对变化、CI、原始中位数和逐对序列。对 faults 的零分母改报绝对配对差。CI 在同一 input/mode 内对整对重采样，固定种子、10,000 次。主要首帧收益在 T1/H1 cold 两层使用同时 95% 区间；预注册 Bonferroni 两层各取双侧 97.5% 区间。其余区间按各自护栏判读。
4. **拟定验收线。** 正式前由负责人批准或调整，封存后固定。正确性及 ABI/映射错误为零。启动收益要求至少一个主要 cold 首帧层的同时区间上界 ≤−1%。稳态收益要求 T1 warm ns/frame 上界 ≤−1%，启动与稳态分别判定。T1/H1 首帧的各 cold/warm 层以及已登记的 T1/R1/R2 稳态 ns/frame 与 cycles/frame 的非劣上界 ≤+1%；H1 warm batch 同一线适用；若无法完成合格的 batch，CABAC 稳态护栏保持 UNKNOWN，结果仅供探索。R1/R2 若样本只做冒烟，其非劣证据为 `UNKNOWN`，不能据此做正式晋升。DSO code-mapping RSS 按固定取样点算候选减对照的绝对差，单侧上界 ≤16 KiB（设备 4 KiB 页上为四页）。进程组 PSS 独立取样，单侧上界 ≤max(1 MiB, 对照 2%)。若 pilot 的取样噪声大于对应容差，改进同点取样或保留 INCONCLUSIVE。major faults 采用绝对配对差，拟定上界 +1 次/进程，minor faults 拟定为 +10 次和基线 2% 中较大者。I-cache/iTLB 是诊断指标，单列缺失及证据限制。无合格区间、运行权限或硬件计数，保留 `INCONCLUSIVE` 或 `UNKNOWN`。非劣失败按该配对回退至 A2 或 A1。
5. **归档和准入。** 保留私有输入、逐对顺序、原始时间戳、oracle、PMU、温控、载入核验、分析方法和回退证明。公开归档使用可发布派生结果与必要哈希。启动或稳态可分别报告获益证据。E1 晋升需启动收益与全部强制护栏，纯 CDSort 晋升需稳态收益与全部强制护栏。PMU、正确性、授权、回退或必需指标未达门禁时保持 HOLD。 [原门禁回执](PHASE3_L3_PREFLIGHT_REPORT.md#4-分开登记的正式收益门禁) · [公开归档范围](../../PUBLIC_ARCHIVE.md)
