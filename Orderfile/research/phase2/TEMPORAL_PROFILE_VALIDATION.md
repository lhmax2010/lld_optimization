# Phase 2.2b Temporal Profile 验证

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

## 主 profile 与实验控制

固定 Tizen LLVM 22.1.8 的 `llvm-profdata` 将合成 `:ir` / `:temporal_prof_traces` 文本转换为 indexed profile v13。主输入只有一条权重 1 的 trace，依次为 `boot_b, pair_tail, boot_a, boot_leaf, profile_absent`。主合并为单线程，reservoir 8、最大长度 5。实际 show 为 `samples=1 seen=1`，`order --num-test-traces=0` 产生 5 名且顺序匹配预置 oracle。两次独立生成的 profile、name list 和 trace 完全一致。[源文本](evidence/2.2b/inputs/main.proftext) · [原始 show](../../PUBLIC_ARCHIVE.md) · [原生名单](../../PUBLIC_ARCHIVE.md)

主 profdata SHA256 为 `a4d2ba42f668b6f7ceba7449edce2cc428d7edfb066d2c09721ac917112387fb`，原生名单 SHA256 为 `1df1d5823fbdd818b70e87611007d8e30d832b472da3547a2c8d268d16b55629`。runner 在汇编前锁定这两个值，A1/A2/E0/E1/F0 各次链接均传同一路径的 profdata。F0 实际以 startup BP 读取，E0/E1 消费同一 profdata 生成的原始名单，A1/A2 关闭 BP。profile-only 敏感性结果不作为任何主组输入。[生成前置锁](../../PUBLIC_ARCHIVE.md) · [主组 argv](../../PUBLIC_ARCHIVE.md)

## Trace、长度、Reservoir 与输入顺序

α、β 各提供两条合成轨迹。表中记录 `llvm-profdata show` 实证的顺序和长度。每个设置以同一命令独立生成两次，indexed 字节、解码结果及有生成时的 orderfile 均相同。

| Case | 输入顺序 | 最大长度 / cap | 保留 / seen | 保留权重顺序 | 各 trace 长度 |
|---|---|---:|---:|---|---|
| retain_ab | α → β | 5 / 8 | 4 / 4 | 101, 102, 201, 202 | 5, 5, 5, 5 |
| retain_ba | β → α | 5 / 8 | 4 / 4 | 201, 202, 101, 102 | 5, 5, 5, 5 |
| short_ab | α → β | 3 / 8 | 4 / 4 | 101, 102, 201, 202 | 3, 3, 3, 3 |
| reservoir_ab | α → β | 5 / 2 | 2 / 4 | 101, 102 | 5, 5 |
| reservoir_ba | β → α | 5 / 2 | 2 / 4 | 201, 202 | 5, 5 |
| drop_ab | α → β | 0 / 8 | 0 / 0 | 无 | 无 |

全保留条件下，逆序改变 serialized profile 哈希，本例原生产生的名单保持一致。cap 为 2 时，两个次序保留不同的轨迹并产生不同名单。长度 3 保留每条 trace 的精确前缀，`profile_absent` 从合并后名单消失。长度 0 的 `seen` 也为 0，符合 writer 在全部裁掉后提前返回的实现，这个值不可当成采集阶段的未采样证明。[对照 TSV](evidence/2.2b/audit/PROFILE_SENSITIVITY.tsv) · [解码与哈希](../../PUBLIC_ARCHIVE.md) · [writer 截断及 reservoir](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/ProfileData/InstrProfWriter.cpp#L334)

实验只验证锁定输入、版本、合并线程和 affinity 下的重复性。它不证明有界 reservoir 对输入倒序不变，也不推断一般的采样分布。`order --num-test-traces=1` 对唯一主 trace 被正确拒绝，避免空训练集。主比较不使用 Offline 的留出页代理。Native BP 只读汇总的页代理同样与实际 ELF 页集合分开。[留出负例](../../PUBLIC_ARCHIVE.md) · [order 实现](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/tools/llvm-profdata/llvm-profdata.cpp#L3424)

## 真实 ARM32 Temporal Runtime 准入

**状态 `BLOCKED`。** 已检查源级与驱动入口，未构建或执行插桩目标。

| 检查点 | 实际证据及下一阶段条件 |
|---|---|
| Frontend 和 ABI | 固定 clang 的 ARMv7l softfp/Thumb `-###` 显示 `-fprofile-generate -ftemporal-profile` 传入 `-pgo-temporal-instrumentation`。未配置的 `-fuse-ld=lld` 在保留根无法解析，改用同一已锁定 ld.lld 的 `--ld-path` 后 driver-only 打印成功。实际产品 target、ABI 和 resource/runtime 路径仍应独立确认。 [原始诊断](../../PUBLIC_ARCHIVE.md) · [固定 linker 预演](../../PUBLIC_ARCHIVE.md) |
| Runtime 包 | source 的 profile 支持列表包含 ARM32，构建仍受目标、OS 与 sanitizer 条件限制。打印的 linker argv 选中该 sysroot 的 `usr/lib/clang/22/lib/armv7l-tizen-linux-gnueabi/libclang_rt.profile.a`，此 archive 在查验根中不存在。后续须具备与目标匹配的 compiler-rt profile archive，复核 ARM EABI/浮点属性、版本、符号、依赖及实际链接命令。该缺口只针对已查的保留根。 [ARM32 支持](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/compiler-rt/cmake/Modules/AllSupportedArchDefs.cmake#L92) · [构建条件](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/compiler-rt/cmake/config-ix.cmake#L844) |
| Instrumentation 与输出 | Temporal variant flag、首 probe 及 `__llvm_profile_set_timestamp` hook 有 source 证据。runtime 对首次命中写入递增值，属于记录先后而非业务墙钟；当前源码是普通计数器递增，多线程顺序需要额外验证。真实验证应以确定性单线程小程序、可写的独立 per-run `.profraw`、确证的 raw magic/variant 和点位先后为先。 [插桩](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Transforms/Instrumentation/PGOInstrumentation.cpp#L1009) · [lowering](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Transforms/Instrumentation/InstrProfiling.cpp#L1177) · [runtime hook](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/compiler-rt/lib/profile/InstrProfiling.c#L21) |
| 离线读写与验收 | Temporal runtime 拒绝在线合并，应独立保留文件并离线合并。raw reader 过滤 0 / all-ones timestamp 后排序，需保留原始 trace 数及 profile 生成/消费工具匹配。只有获得已授权的真实 ARM32 执行、可读 raw trace、可重复入口顺序和同一 profile 的消费证据才关闭端到端门禁。 [禁止 runtime merge](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/compiler-rt/lib/profile/InstrProfilingMerge.c#L129) · [RAW reader](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/ProfileData/InstrProfReader.cpp#L751) · [上游 E2E 测试范式](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/compiler-rt/test/profile/instrprof-timestamp.c#L1) |

主矩阵只执行主机上的工具，生成的 ARM ELF 均未执行。合成 indexed profile 证明后端消费路径与布局效果。真实 ARM32 runtime、产品阶段和性能验收为独立问题。[主报告](PHASE2_2B_REPORT.md)
