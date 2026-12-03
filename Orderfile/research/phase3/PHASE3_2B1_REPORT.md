# Phase 3.2b-1 · FFmpeg ARMv7l Real Temporal Profile PoC

**验收建议为 PASS_WITH_OPEN_ISSUES。** FFmpeg 8.0.1 的最小 H.264 构建通过 QEMU 解码与真实 Temporal profile 端到端验证。现有 AutoFDO Release 对象的唯一精确匹配和已知字节映射均低于 G0 的 90% 门槛，**E0、E1、F0 保持 HOLD**。FFmpeg 实机 A/B 维持 HOLD。 [G0](evidence/3.2b1/g0.json) · [数据 TSV](TEMPORAL_PROFILE_METRICS.tsv) · [函数身份](FUNCTION_IDENTITY_MAPPING.md)

## G0 与最小构建

| 冻结项 | 实际确认 |
| --- | --- |
| 源码与范围 | FFmpeg 8.0.1，Tizen commit `5fe76358596f66e955f005094e6f34ca525ab23d`，tree `2d8e24488dc1bc60a39f8271a859abcd108cc3c6`。临时副本在 `libavcodec/utils.c` 附加四个标记函数。构建 H.264 decoder/parser 所需的共享 `libavcodec`、`libavutil` 和测试启动器。 |
| LLVM、ABI 与 runtime | 使用已验收的 Tizen LLVM/Compiler-RT `22.1.8-1.6.armv7l` 隔离 SDK，ARMv7-A Thumb-2、NEON、softfp，QEMU 5.2 `cortex-a15` user-mode。对 `libavcodec` 的 C 源及 DSO 链接启用 Temporal，ARM 汇编仍参与解码。目标 Clang 和 LLD 直接通过 QEMU 执行。 |
| 训练输入 | 公开 FATE `AUD_MW_E.264`（100 帧）和 `SVA_BA1_B.264`（17 帧），均为 176×144。宿主 FFmpeg 的逐帧 CRC 与锁定源码 FATE 参考数据行一致，再以其 I420 逐字节输出作 oracle。 |
| 资源 | 预先限制 `-j3`、构建 600 秒、单进程峰值 RSS 1 GiB、scratch 2 GiB、每次 QEMU 45 秒。实际构建 126.23 秒、峰值 RSS 289,196 KiB、含映射分析的 scratch 约 132 MiB。首轮 configure 缺 host compiler，随后显式选用宿主 GCC，并通过 QEMU 执行 Clang 展开的分段汇编命令。目标工具和输入沿用 G0 锁定值。 |
| Release 基线 | 只读核对 Phase 3.1 已有 R-A1 ELF、Map 及 363 个 FFmpeg ET_REL 对象哈希。训练与 Release 在 AutoFDO、组件集合和内部 linkage name 策略上有可观测差异。 |

[构建配置](evidence/3.2b1/configure.stdout.txt) · [资源回执](evidence/3.2b1/build.resources.txt) · [产物哈希](evidence/3.2b1/run-artifact-sha256.json) · [FATE 样本目录](https://fate-suite.ffmpeg.org/h264-conformance/) · [FFmpeg 8.0.1 FATE 定义](https://github.com/FFmpeg/FFmpeg/blob/n8.0.1/tests/fate/h264.mak)

## 解码、DSO runtime 与阶段标记

- 六个独立进程均通过完整 I420 字节比对。用 `dladdr` 确认 decoder 与 marker 位于同一个已加载的 `libavcodec.so.62`。该 DSO 链入冻结的 `libclang_rt.profile-arm.a`，含 `__llvm_prf_*` 节及本地隐藏的时间戳和写出函数。启动器及 `libavutil` 不含 profile 节。每个 profraw 含实际 DSO Build ID `5b4fec28aa6fda4603cc531e2322d65542812105`。 [实际链接 argv](evidence/3.2b1/dso-link.jobs.txt) · [ELF 与 runtime](evidence/3.2b1/dso-runtime-evidence.txt) · [运行输出](evidence/3.2b1/decode-outcomes.txt)
- 单线程 AUD 和 SVA trace 分别为 200 和 185 项。四个标记的 1-based 位置分别为 **1,157,183,200** 与 **1,164,168,185**，对应打开解码器之前、首帧输出、开始 flush、完成释放。trace 身份无重复，且均存在于 profile 字典。启动映射采用首帧标记前的函数并集。该顺序只表示首次访问，稳态重复路径和未插桩汇编超出 trace 范围。 [AUD trace](evidence/3.2b1/profiles/AUD1.trace) · [SVA trace](evidence/3.2b1/profiles/SVA1.trace) · [字典检查](evidence/3.2b1/profile-dictionary-check.json)
- 两次启用 frame threading 的诊断均输出相同 I420 和 222 项 trace，函数集合相同，**36 个顺序位置不同**。首帧标记由第 174 变为第 176，raw 哈希不同。该 DSO 的 ARM 时间戳使用普通 load/store 读取并递增共享计数器。双线程结果单列，线程间首次访问的确定性与完整性为 UNKNOWN。 [重复性](evidence/3.2b1/profile-reproducibility.json) · [实际 ARM 指令](evidence/3.2b1/timestamp-disassembly.txt) · [LLVM runtime](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/compiler-rt/lib/profile/InstrProfiling.c#L21-L27)

## Profile 与 Orderfile

固定 AUD1、SVA1 输入次序，单线程 merge、reservoir 8、长度上限 4096。两条 trace 都保留且长度与各自 raw 一致。Orderfile 共 207 个 profile 身份，含四个 PoC marker。 [原始索引 profile](evidence/3.2b1/profiles/canonical.profdata) · [生成的 Orderfile](evidence/3.2b1/profiles/canonical.order) · [复验命令](evidence/3.2b1/REPLAY.md)

| 对照 | 实测 |
| --- | --- |
| 重复采集和固定顺序 merge | 两场景各自两次 raw SHA256 一致。重复 merge 和改用后一次 raw 的索引与名单哈希均一致。 |
| 调换输入顺序 | 两条 trace 的保留次序反转，索引哈希改变，此夹具的 order 哈希一致。 |
| 长度上限 32 | 保留两条 32 项的前缀，共移除 321 项，首帧、flush 和结束标记被截断。 |
| Reservoir 容量 1 | seen=2、retained=1，保留 AUD trace。固定次序复跑的保留结果和哈希一致。 |

## 布局准入

| 路径 | 决策 | 复核条件 |
| --- | --- | --- |
| E0 · 显式 Orderfile | **HOLD** | 完整 trace 的非 marker 精确匹配为 123/203（60.59%），首帧前为 110/162（67.90%）。需要使最终交付给 LLD 的 Release 名单达到已登记门槛，并锁定后续 .text、Thunk、ABI 门禁。 |
| E1 · Orderfile + CDSort | **HOLD** | 等 E0 具备可信输入，再成对验证残余 CDSort。 |
| F0 · Native BP | **HOLD** | 原 profile 的 Root 匹配数量与精确匹配相同。需先解决静态 linkage name、首帧窗口与多节归属。Native BP 生效和节位置为 UNKNOWN。 |

本轮结果限于 QEMU 解码、profile 生成和对已有 Release 的离线映射。原 L3 H1 继续作为独立 held-out。 [详细覆盖率](FUNCTION_IDENTITY_MAPPING.md) · [Phase 3 计划](../phase2/PHASE3_EXECUTION_PLAN.md)
