# Tizen headed ARMv7l ThinLTO：从实际镜像筛选 RPM 候选

**日期：2026-12-08。结论：**已完成镜像安装、静态消费者、历史 G0 映射和当前源码/构建日志的有界关联；推荐 **GStreamer、EFL、Dali3 adaptor、CoreCLR** 四个分层候选。`.26` 真机计时准入 **BLOCKED**，本轮没有上传载荷、运行 Benchmark 或测得新的性能/PSS 收益。Chromium 当前 GN 配置已经请求 ThinLTO；SQLite 的主 DSO 由单个 `sqlite3.c` 构建，因此均不列为新的“开启 ThinLTO”首轮实验。

## 1. 镜像与设备身份、准入

使用已校验的 Baseline QuickBuild **1247737** headed ARMv7l：发布 archive SHA-256 `3a47ea9c7ea05c3f9756ecd265694996a04cc52e23e269c1f0ff93f46c536207`，snapshot `20261203.094314`，安装清单 1,250 项、rootfs ELF 2,838 项。只读取其现成 [ELF inventory](../quickbuild_image_validation/matched_baseline_1247737/baseline-elf-inventory.csv)及本轮保存的 [相关 RPM 安装行](raw/installed-packages-selected.txt)、[DT_NEEDED 精简索引](raw/needed-index.json.gz)、[目标文件存在性投影](raw/rootfs-selected-paths.json)、[G0 目标映射投影](raw/g0-selected.csv)；完整本地原件的 SHA-256 在 [投影来源](raw/projection-provenance.json)。没有重新扫描镜像。运行 `python3 analyze_existing.py` 可从已发布输入复算本轮 CSV。

仅连接授权的 `192.168.108.26:26101`；`id` 为 owner UID 5001，`uname -m` 为 `armv7l`，`/etc/tizen-release` 给出同一 headed snapshot。`/lib/ld-linux.so.3`、`/lib/libc.so.6` SHA-256 分别为 `d7039e125c02fc92c2432474ff50c9f5eb487be08bda8013035677b8803bfe63`、`c81b7a9460550c3715e6ffdfd490b1afdb43fa7a4a12244fd1c9833c00d9fe97`。本轮没有在 `.26` 上逐文件复核候选 ELF 哈希或实际进程映射，故设备文件级同一性与当前加载状态仍 **UNKNOWN**。

五秒间隔的两段 `/proc/stat` 显示 CPU0 **100.00%、95.84% 忙**；CPU2/CPU3 本次分别仅 3.78%/3.37%、4.36%/2.19% 忙。温度 37.972–39.433 °C，四核频率快照均 1,500,000 kHz，`eth0/carrier_changes` 在约十秒内由 **177→178**。这既复核了先前单核异常仍存在（本次迁移到 CPU0），又出现链路计数变化。不能确认独占、稳定的计时窗口；立即停止设备工作。原始只读输出：[device-admission.txt](raw/device-admission.txt)，计算口径：[admission-cpu.csv](admission-cpu.csv)。没有 `sdb root on`、进程终止、设备文件、权限或系统设置变更。

## 2. 三个已有 A/B 包的真实产品位置

下表“安装”来自 1247737 发布镜像；“G0”来自 **20261127.023012 的另一台 RPi4** 三轮 Idle 数据，不是 `.26` 当前镜像的性能/PSS 基线。G0 的未哈希路径或不匹配 SHA 不可直接归因到 1247737 文件。逐 ELF SHA、包版本、映射和静态消费者见 [image-installation-and-g0.csv](image-installation-and-g0.csv)、[reverse-needed.csv](reverse-needed.csv)。

| 包 | 1247737 安装与静态消费者 | G0 Idle 观察 | 本轮决策 |
|---|---|---|---|
| HarfBuzz `8.2.2-0` | 主库、subset、ICU、Cairo DSO 均在镜像；无 `hb-shape`/`hb-subset` CLI。主库有 **6** 个直接 DT_NEEDED 消费者，包括 Dali adaptor、Evas、LWE common。 | 主库路径映射 **5** 进程、PSS **132 KiB**；G0 未保留该文件的 SHA，不能确认与 1247737 字节相同。subset 未见 Idle 映射。 | **保留条件设备 Pilot**：本地 RPM −7.78%、ELF −11.33%、`.text` −10.30% 是可复用体积证据；新增 `libgcc_s.so.1`/`GCC_3.5` 需求必须先在真机 loader/功能测试中通过。当前不声称性能或 PSS 收益。 |
| RE2 `20250812-1` | `libre2.so.11` 已安装，直接静态消费者为 `libgrpc.so` 和 `libgrpc_authorization_provider.so`。 | 三次 Idle 均未观察到 `libre2` 映射；不能推断业务运行时绝不会加载。 | 本地 RPM −4.00%、ELF −5.44%，先保留为机制验证。只有证明 gRPC 业务路径频繁加载且固定 ARM Benchmark 可用，才恢复性能 Pilot；现有 task_b 只有 `FullMatch` 功能 smoke，没有已审定的性能可执行载荷。 |
| FFmpeg `8.0.1-1` | `libavcodec`、`libavformat`、`libavutil` 等 DSO 安装；**没有 `/usr/bin/ffmpeg`**。`libavcodec` 有 5 个直接静态消费者，包括 `gst-libav`、libheif、OpenCV。私有 A/B bundle 的 `ffmpeg` executable 只代表实验负载。 | `libavcodec` 路径映射 **2** 进程、PSS **188 KiB**；`libavutil` **2** 进程、**136 KiB**，未保存目标 SHA。 | 多媒体业务路径值得测，但主 RPM **+5.61%**、总 ELF +5.06%；真机性能、内存及功能未测前 **不进入镜像级 ThinLTO**。 |

此前 HarfBuzz/FFmpeg 的 QEMU 功能结果和 RE2 QEMU `FullMatch` 结果不作为 ARM 设备速度证据。由于设备准入失败，本轮三包的真实 ARM 延迟、吞吐、CPU Time、代码驻留、PSS、Private Dirty、ABI/EHABI 运行语义均为 **NOT_TESTED/UNKNOWN**；未按样本缺失情形计算任何百分比。

## 3. 新候选：按实际业务链路与可验证性排序

[候选清单](candidate-priority.csv)绑定了官方 SRPM/VCS、历史映射、直接依赖和 build-root 数量。G0 的 PSS 是**旧镜像真实驻留成本**，并非 CPU 热点、ThinLTO 可节省量或 `.26` 当前值；目前没有同设备采样的 CPU profile，因此“性能热点”仅为业务路径/可测试工作负载假设。

| 优先级 | 源包 / 目标 | 已安装、实际使用证据 | ThinLTO 机会与测试入口 | 构建/兼容性门槛 |
|---:|---|---|---|---|
| 1 | `gstreamer-1.24.11-42`：`libgstreamer`、`libgstbase` | `gst-launch-1.0` 已安装；核心 DSO **206** 个直接 DT_NEEDED 消费者，G0 核心库 2 进程/PSS 520 KiB；hash 未核实。 | Meson 多库及插件路径，固定本地音视频文件经 `gst-launch-1.0` 完成解码/转换和输出哈希，可比较管线 CPU/吞吐。 | 当前日志显示 Clang + `ld.lld 22.1.8`；409 个构建根 NEVR，旧本地根仅 196 个精确重合。先隔离一个 DSO/管线，保留插件 ABI。 |
| 2 | `efl-1.25.1-0`：Evas/Ecore | `elementary_test` 已安装；Evas/Ecore 静态直接消费者 **64/84**；G0 各自 2/6 进程、PSS 384/224 KiB，SHA 未核实。 | Meson 多 DSO UI 代码；可设计固定 canvas/动画帧、布局更新与启动场景。 | 先冻结可重复 UI 输出和帧/CPU 口径；286 个构建根 NEVR，旧根 133 个重合；插件和公开 ABI 检查不可省。 |
| 3 | `dali3-adaptor-3.0.0-1`：Dali adaptor | 34 个直接 DT_NEEDED 消费者（启动动画、输入法、UI 等）；G0 4 进程/PSS 1,189 KiB，但 G0 SHA **不等于** 1247737。 | CMake C++ adaptor/插件图，适合 owner 固定真实 UI 启动、帧处理工作负载。 | 459 个构建根 NEVR，旧根 233 个重合；须先有同版本业务 oracle 和 C++ ABI/EHABI 门禁。当前 **owner-gated**。 |
| 4 | `coreclr-10.0.10-0`：CoreCLR/CLR JIT | G0 两个文件 SHA **均匹配** 1247737；各映射 3 进程，PSS 2,546/1,345 KiB。`corerun` 已安装；运行时通过动态宿主加载，不能用零直接 DT_NEEDED 判断不使用。 | 大型原生运行时/JIT，潜在跨单元机会；固定托管代码编译与执行负载可测 CPU/驻留。 | 公开 SDK 原生 `.a` 合同、EHABI 与 JIT/GC 兼容是首要门槛。154 个构建根 NEVR，旧根只 21 个重合。首轮仍维持现有 ThinLTO opt-out，**owner-gated**。 |

当前成功的官方构建日志与 source repodata 已保存：[buildlog-evidence.csv](buildlog-evidence.csv)、[source-rpm-evidence.csv](source-rpm-evidence.csv)、[逐项构建根 NEVR](buildroot-dependencies.csv)、`raw/buildlogs/`。SRPM SHA 是**官方 repodata 声明值**；本轮没有下载 SRPM 本体，也未验证其本地文件哈希。构建根数字是日志中 `keeping/cumulate` 的 NEVR 数，**不是** spec 的直接 BuildRequires 数；旧根精确重合数只用于说明现有 GBS 不是同一依赖闭包。

四个新候选的当前日志均设置 Clang；GStreamer/EFL 的 Meson summary 直接打印 `ld.lld 22.1.8`。Dali/CoreCLR 日志没有最终 linker 进程 argv，其实际 linker 身份为 **UNKNOWN**。这些日志未打印 `-flto=thin`，不能仅靠字符串缺失证明每个输入对象没有 LTO；首轮 Baseline 须保存实际编译 argv、对象魔数、最终链接 argv/响应文件和 backend 证据。原始优化级别保持包的真实命令，不能一律假定是 `-Os`。

## 4. 不列为新“ThinLTO 开启”实验的热点

- **Chromium-efl：**确实已安装，G0 的 `libchromium-impl.so` PSS 21,840 KiB、`libv8.so` 6,892 KiB，两者 SHA 与 1247737 对应文件相同。但当前 1247737 Chromium ARM buildlog **1648 行 `use_thin_lto=true`、1658 行 `lto_level="z"`**，且 `use_lld=true`；实际 final linker argv/bitcode/backend 未保留，故其生效状态为 **配置已请求、backend UNKNOWN**。不能再把它作为 native→ThinLTO 单变量包。其产品 CPU 热点也尚未被量测。
- **SQLite：**`libsqlite3` 已安装、83 个直接静态消费者；G0 路径映射 24 进程、PSS 904 KiB，但 G0 SHA 与 1247737 不同。当前 Base buildlog **483–484 行**显示共享库由单个 `sqlite3.c → sqlite3.o → libsqlite3.so` 生成。ThinLTO 缺少主要跨编译单元机会，不因广泛安装而强行构建；它更适合作为后续单 TU 编译或运行库优化研究，不在本轮。
- **GLib/GIO：**`libgio` 有 196 个直接静态消费者；G0 路径在 41 个进程映射，但 SHA 与新镜像不符。现有平台适配证据显示 `glib2-devel-static` 交付公开 `.a`；其 ABI/静态归档和广泛依赖要求比当前性能假设更强。暂不启用整包 ThinLTO。

## 5. 最小后续 A/B 门槛

1. 优先 **GStreamer 单包**：先恢复与 `20261203.094314` Unified + `20261203.022926` Base 匹配的依赖根，固定同一源码/VCS、原始优化级别、SIMD、构建参数及插件集合。Baseline 原配置；Candidate 只在该包编译与最终链接加 ThinLTO，保持公开归档 native。保存 Clang/LLD 哈希、完整 argv/响应文件、bitcode 魔数、backend 行为、构建时间/峰值 RSS、ELF/RPM/PT_LOAD、导出/版本/SONAME/DT_NEEDED/EHABI/安全属性。若不能保住单变量或插件加载/功能，立即停止。
2. 只有 GStreamer 证明可控后，EFL 用固定 UI 画面/帧路径；Dali 需 owner 给出业务 oracle；CoreCLR 需 owner 首先解决公开归档和托管运行时兼容合同。不要因为 G0 PSS 排名就同时启动四包构建。
3. 真机性能只在 `.26` 无饱和核心、链路和频率稳定、负载独占、私有载荷/实际映射身份匹配后进行。先有界 ABBA/BAAB pilot，计时与 smaps 分开；固定输入和功能输出，记录全部样本。没有同设备真实数据前，**不提出镜像级 ThinLTO 推广收益**。

**本轮状态：** `IMAGE_INSTALLATION=PASS`（发布镜像）、`G0_REUSE=PASS_WITH_VERSION_LIMITS`、`SOURCE_METADATA=PASS`、`CURRENT_BACKEND_IDENTITY=UNKNOWN`、`DEVICE_ADMISSION=BLOCKED`、`DEVICE_PERFORMANCE=NOT_TESTED`、`IMAGE_QB_READINESS=BLOCKED`。没有新 RPM、QuickBuild 或设备侧副作用。
