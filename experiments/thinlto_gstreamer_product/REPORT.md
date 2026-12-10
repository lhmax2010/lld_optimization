# GStreamer 1.24.11 ThinLTO 单包 A/B

> **2026-12-10 PM 归因更正：** 本报告的测量数据保持有效。但 157 个 ELF 的 −107,556 B 主要来自 libgcc 除法 helper 由静态副本改为 `libgcc_s` 动态导入（[T3](../thinlto_runtime_helper_binding_2026_12_10/REPORT.md)），不是 ThinLTO 代码优化；本地原型恢复大部分静态绑定后 `.text` 比原生 +5,500 B（[T5](../lld_libcall_static_binding_prototype_2026_12_10/REPORT.md)）。

**状态（2026-12-08）**：BUILD **PASS**；THINLTO_BACKEND **PASS**；静态体积 **已测量**；安全属性 **PASS（静态）**；严格导出 ABI **FAIL（1 个弱符号差异）**；基础管线 **PASS（隔离 QEMU 功能测试）**；ARM 真机性能/内存 **NOT_TESTED**。当前**不建议进入镜像级 QuickBuild**：先处理导出符号差异，再以私有载荷完成真机业务性能验证。

本轮仅在工作区构建 GStreamer；未连接设备、修改系统配置、启动 QuickBuild、改动 LLVM 或重建旧 FFmpeg/HarfBuzz 产物。EFL 后备构建未启动，因为 GStreamer 构建成功。

## 输入和单变量边界

| 项目 | 固定输入或验证结果 |
|---|---|
| 源码 | 官方 `gstreamer-1.24.11-42.src.rpm`；SHA-256 `883b66c63534fd4861af215df921c7526ccda669f091c7e3b480259bfb74c16a`；spec VCS `platform/upstream/gstreamer#246a202e6f1d71395e39801862b2784c87965c5a`。原始 tarball/发行版补丁哈希见 `source-manifest.json`。 |
| 仓库 | [Base `20261203.022926`](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Toolchain/tizen-base-toolchain_20261203.022926/repos/standard/packages/) 和 [Unified `20261203.094314`](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261203.094314/repos/standard/packages/)，配置见 `gbs-matched.conf`。原始 `gbs_lld.conf` 未修改。 |
| 依赖 | 实际构建根的 **409/409 NEVR** 与该包官方构建日志逐项一致，见 `evidence/dependency-identity.json` 和 `evidence/candidate-dependency-identity.json`。NEVR 一致不等于逐 RPM 内容哈希相同；两侧复用同一冻结仓库和缓存。 |
| 工具链 | 两侧均 Clang 22.1.8-3.1 / LLD 22.1.8-3.1。实际 x86 构建加速器 Clang SHA-256 `a4503090eb8ae65bf9a26778cfb38d962b2ce719c79ed5385a888940835cf92a`；`ld.lld` SHA-256 `16ca0f9ba691a4cd96e61bed60b3655dad146293b89a58778b61a6f58bf8309d`，见 `evidence/toolchain-identity.json`。 |
| 隔离 | GBS 私有 build root、用户/挂载/PID 命名空间、宿主只读投影；`--threads=1`、`_smp_mflags -j1`。两侧分开构建根；目标为 ARMv7l/Thumb-2/NEON/softfp。 |
| 单变量 | Candidate 仅给 Meson 加 `-Db_lto=true -Db_lto_mode=thin -Db_lto_threads=1`。完整改动在 `candidate-spec.diff`；`evidence/meson-option-diff.json` 仅显示 `b_lto`、`b_lto_mode`、`b_lto_threads` 变化。原 spec 的插件配置、宏、编译优化等级及其他参数保留。 |

两侧原始 `CFLAGS`、`CXXFLAGS`、`LDFLAGS` 字节哈希相同（`evidence/flag-identity.json`）。Meson 实际编译命令中 `-O2` 后面仍有 RPM 的 `-Os`，前端有效优化等级为 `-Os`。ThinLTO 链接命令自然增加 `-plugin-opt=O2` 和 `mcpu=generic` 等后端参数：这是 Meson/LLD 22.1.8 的 ThinLTO 实现行为，**不能声称 ThinLTO backend 仍为 `-Os`**。这个后端差异属于启用 ThinLTO 的实际代价，不是额外手工调优。

## 构建和 ThinLTO 生效证据

GBS 两侧均 `1/1` 源码包成功，Meson/Ninja 均完成 `1541/1541` 目标，分别生成 32 个 RPM。完整 GBS 和 `execve` 日志、资源记录在 `logs/`；两侧 Core、libgstbase、gst-launch 的实际编译/最终链接 argv 在 `evidence/{baseline,candidate}/`。这些目标没有响应文件。`evidence/link-argv-diff.json` 表明 Core 和 libgstbase 的非 LTO 最终链接 argv 相同，Candidate 增加六个 ThinLTO plugin 参数；实际调用了同一哈希的 `/emul/usr/bin/ld.lld`。

Baseline `gst.c.o` 是 ARM ELF32 本地目标文件，Candidate 是 LLVM bitcode（`42 43 c0 de`），带 `GLOBALVAL_SUMMARY_BLOCK`；候选编译 argv 有 `-flto=thin`。最终 Candidate DSO 是 ARM ELF32 本地机器码，实际 LLD 链接命令含 `-plugin-opt=thinlto`、`jobs=1`，说明后端产出已被链接。诊断重放还生成 348,792 字节 combined index（`evidence/candidate/link-replay/replay-core.so.index.bc`），`llvm-bcanalyzer` 识别 `COMBINED_*` summary 记录。**该重放因只读输入目录阻止 `--save-temps` 写逐模块临时文件而退出 1；它只证明 index 可生成，不是独立的完整重放成功证据。** 正式 RPM 链接已成功。

## 静态体积结果

以下为同一 SRPM 产出的 157 个逐路径配对 ELF；RPM 数据来自 32 对实测文件。差值为 Candidate − Baseline。PT_LOAD 为各 ELF 的 `p_filesz` 求和，不能解释为实际 PSS。

| 指标 | Baseline | ThinLTO | 差值 | 变化 |
|---|---:|---:|---:|---:|
| 157 ELF 文件字节 | 13,866,904 | 13,759,348 | −107,556 | −0.776% |
| `.text` | 8,248,288 | 8,138,928 | −109,360 | −1.326% |
| PT_LOAD 文件字节和 | 13,639,036 | 13,531,464 | −107,572 | −0.789% |
| `.rodata` | 2,338,169 | 2,335,832 | −2,337 | −0.100% |
| `.data.rel.ro` | 149,396 | 149,964 | +568 | +0.380% |
| `.dynsym` | 581,280 | 585,088 | +3,808 | +0.655% |
| `.dynstr` | 895,057 | 899,465 | +4,408 | +0.492% |
| `.rel.dyn` | 149,560 | 147,984 | −1,576 | −1.054% |
| `.ARM.exidx` | 175,704 | 167,928 | −7,776 | −4.426% |
| 主 `gstreamer` RPM | 803,392 | 806,696 | +3,304 | +0.411% |
| 13 个运行时 RPM 合计 | 5,717,864 | 5,717,676 | −188 | −0.003% |
| 13 个 debuginfo RPM 合计 | 12,269,816 | 12,875,272 | +605,456 | +4.935% |

压缩后运行时 RPM 总量几乎未变，不能用 ELF 的 107,556 字节下降宣称镜像或内存收益。13 个 debuginfo RPM 增大，所有 32 个 RPM 合计增加 602,616 字节。ARM ELF32 使用 REL；本实验没有引入 RELR，`.relr.dyn` 两侧均为零。`R_ARM_RELATIVE` 16,920 → 16,725；`R_ARM_JUMP_SLOT` 28,030 → 28,231。逐 ELF、逐 RPM 原始表分别见 `analysis/elf-comparison.csv`、`analysis/rpm-comparison.csv`，原始解析和汇总见 `analysis/elf-raw.json`、`analysis/summary.json`。

| 重点目标 | ELF Baseline → ThinLTO | `.text` 差值 | 说明 |
|---|---:|---:|---|
| `libgstreamer-1.0.so.0.2411.0` | 910,980 → 917,776 | +6,644 | 核心库反而增长；真机频繁调用路径需单独测。 |
| `libgstbase-1.0.so.0.2411.0` | 377,404 → 376,260 | −1,364 | 小幅下降。 |
| `gst-launch-1.0` | 26,052 → 24,988 | −1,204 | 完整 executable 也参与 A/B。 |
| `libges-1.0.so.0.2411.0` | 638,180 → 657,572 | +19,392 | 最大单 ELF 增量。 |

## ABI、EHABI、安全和功能

157/157 个 ELF 的 SONAME、DT_NEEDED、动态标签种类、PT_LOAD/GNU_RELRO/GNU_STACK 权限/对齐和 ELF 架构配对一致；两侧均 157 个 GNU_RELRO，未发现可写可执行 PT_LOAD、可执行栈或 TEXTREL 的新增。`readelf --unwind` 在两侧全部 157 个 ELF 上解析成功，EHABI **格式**门禁通过；C++ 异常展开的业务语义仍 **UNKNOWN**。

严格导出符号比对发现 `libgstcuda-1.0.so.0.2411.0` 的一个 `WEAK DEFAULT FUNC` 导出 `_ZNSt8__detail18__to_chars_10_implIjEEvPcjT_` 在 Candidate 消失，同时该 DSO 不再要求 `GLIBCXX_3.4.30`。同包 157 个 ELF 中未发现对该弱导出的导入，但外部消费者未覆盖。证据见 `analysis/abi-security.json`、`evidence/cuda-export-diff.txt`。这可能是模板实例化/内部化造成的正常 ThinLTO 行为，但**严格 ABI 合同出现差异**；需由组件 owner 判定是否属于公开合同，或在不影响其他参数的前提下确认可保留符号。不得将当前静态 ABI 判为 PASS。

隔离 QEMU ARM 功能 smoke：两侧私有 `gst-launch-1.0`、私有 Core/插件完成固定 WAV → 44.1 kHz 单声道 S16LE 管线，退出码均 0，输出 SHA-256 同为 `4f4b7c1ba22a209f2c54b68aaff483955aeea47af96b00c45a156a628573c2e6`；`LD_DEBUG=libs` 记录实际私有 DSO 路径。两侧 `gst-inspect-1.0` 均报告 114 plugins、527 features，列表输出哈希相同。原始证据在 `smoke/`。这仅验证基础插件发现、协商和音频变换，不覆盖视频、硬件 sink、全部元素、长期稳定性或真实设备性能；QEMU 耗时没有用作收益数据。

## 构建资源与性能验证准备

GBS 外层记录 Baseline 墙钟 45:28.79、user CPU 526.51 秒、max RSS 264,232 KiB；Candidate 墙钟 19:55.31、user CPU 478.00 秒、max RSS 265,648 KiB。Baseline 构建期间宿主 I/O 压力异常、Candidate 又复用热缓存，因此**墙钟差不可归因**。`time -v` 外层 max RSS 不能代表链接器进程树峰值；链接峰值 RSS **UNKNOWN**。当前无真实 ARM 管线延迟、CPU、PSS 或代码驻留结论。

`bench/pcm_12s_48k_stereo.wav`、`bench/run_pipeline.sh` 和 `bench/RUNBOOK.md` 固定输入、输出 oracle、私有 GStreamer 路径与设备测量口径。真机须冻结镜像/loader/依赖及 CPU 条件，用独立进程、平衡顺序和有界次数分别计时与采集 smaps；记录输出、CPU、缺页、温度与频率。FFmpeg A/B 使用已有 `experiments/thinlto_public_perf/` 产物：测 GStreamer 时固定 FFmpeg 一侧；将来测 FFmpeg 时固定 GStreamer 一侧，不能混合两个变量。HarfBuzz 后续真机任务保持原状态，本轮没有操作设备。

## 决策与后续条件

GStreamer 的包级 ThinLTO 编译、bitcode/backend、基本插件和固定音频管线已验证；静态 ELF 有小幅净下降，但主核心 DSO 和 `libges` 增长、运行时 RPM 几乎不变，**没有可证明的产品轻量化或性能收益**。先让 GStreamer owner 审查 `libgstcuda` 弱导出 ABI，再在设备空闲时使用本轮私有 RPM/载荷测核心管线、实际媒体业务、加载 CPU、代码驻留及内存；补足异常路径和 EHABI 语义测试。若 ABI 不能保持、业务回退，或真机无可重复的性能/内存收益，则停止推进该包 ThinLTO；通过后再讨论受控镜像级试验。当前不扩大至 EFL。

## 证据索引

- `inputs/gstreamer-1.24.11-42.src.rpm`、`source-manifest.json`、`candidate-spec.diff`：输入及改动。
- `gbs-matched.conf`、`logs/{baseline,candidate}-build.log.gz`、`logs/{baseline,candidate}-execve.log.gz`、`logs/{baseline,candidate}-build-resources.txt`：配置、完整构建及进程命令证据；日志压缩不改内容。
- `evidence/{baseline,candidate}/*-execve.txt`、`evidence/{toolchain-identity,dependency-identity,candidate-dependency-identity,flag-identity,meson-option-diff,link-argv-diff,ehabi-format-check,cuda-export-diff}*`：工具链与静态门禁。
- `evidence/candidate/link-replay/`：仅诊断 combined index，重放退出 1 的限制见上。
- `artifacts/{baseline,candidate}/`：两侧各 32 个 RPM；SHA-256 总清单为 `SHA256SUMS`。
- `analysis/`、`smoke/`、`bench/`：原始解析、功能 smoke 和设备验证准备。
