# FFmpeg ARM32 CDSort 的 Thunk、体积及 ABI 核对

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**体积门禁通过。** OFF/ON 的 `.text` 均为 3,372,792 B，内部 padding 均为 1,098 B，均含 22 条 thunk、共 264 B，全部是 Thumb-2 tail branch 到 ARM PLT 的状态转换。动态加载和软件功能仍待运行验证。 [量化 JSON](evidence/audit/size-metrics.json) · [Thunk 归因](evidence/audit/thunk-attribution.json)

## Thunk 证据

| 项目 | OFF | ON |
|---|---:|---:|
| Map 中 `.text.thunk` 容器 | 1 | 1 |
| 有符号和机器码证据的 thunk | 22 × 12 B | 22 × 12 B |
| 可绑定到 thunk 的 Thumb 跳转站点 | 147 | 147 |
| Interworking / range-only thunk | 22 / 0 | 22 / 0 |

22 个 `__ThumbV7PILongThunk_*` 的实际机器码均可解析出同名 ARM `@plt` 目标。147 处输入 `R_ARM_THM_JUMP24` 与最终 Thumb 指令可按 Map 输入节和偏移配对。直连 PLT 的距离均在该重定位的范围内，仍需 ARM/Thumb 状态转换。LLD 对这类跳转必须引入 interworking thunk。26-bit ARM 分支规则与本组 Thumb 的选型无关。ON 改变了 thunk 地址及内部先后顺序，目标集合和每条大小不变。 [OFF 站点](../../PUBLIC_ARCHIVE.md) · [ON 站点](../../PUBLIC_ARCHIVE.md) · [ON ARM PLT 反汇编](../../PUBLIC_ARCHIVE.md) · [LLD ARM 分支条件](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Arch/ARM.cpp#L386)

## ELF 和 unwind

| 项目 | OFF | ON | 差值 |
|---|---:|---:|---:|
| `.text` | 3,372,792 B | 3,372,792 B | 0 |
| `.text` padding，含节对齐间隙 | 1,098 B | 1,098 B | 0 |
| `.ARM.exidx` | 10,872 B | 10,968 B | +96 B |
| `.ARM.extab` | 1,472 B | 1,472 B | 0 |
| `.relro_padding`，NOBITS | 1,236 B | 1,172 B | −64 B |
| 完整带符号 ELF | 23,422,660 B | 23,422,724 B | +64 B |

Padding 由 `.text` 大小扣除 Map 中有大小且不重叠的输入和 thunk 节区间。ON 的 `.ARM.exidx` 有 1,371 条记录，OFF 为 1,359 条。22.1.8 按代码地址排列 unwind 索引，可合并相邻且描述相同的记录。重排改变了可相邻合并的边界。逐区间按输入节标识与偏移归一化后，两边 4,564 个非空输入代码节上的有效 descriptor 完全一致，包含 `CANTUNWIND`、内联描述或绑定到同一 extab 输入记录的引用。`.ARM.extab` 的原始字节哈希也一致。96 B 新增索引先令 `.rel.plt` 文件偏移增加 96 B，到 `.init` 时因对齐变成 +64 B，后续保持 +64 B。NOBITS padding 单独列出。 [ELF 节与偏移](evidence/audit/elf-section-placement-deltas.tsv) · [归一化 unwind 核验](evidence/audit/unwind-coverage.json) · [extab 哈希](evidence/audit/extab-bytes.json) · [SyntheticSections.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/SyntheticSections.cpp#L4070)

## 静态 ABI 与构建资源

- ELF32 little-endian ARM EABI5 soft-float 标记、Thumb-2 属性、公有动态符号名及版本、定义/未定义状态、类型、绑定、可见性、大小及函数状态位一致。非空动态符号有 145 条定义、288 条引用。SONAME 为 `libavcodec.so.62`。NEEDED 依次为 `libavutil.so.60`、`libm.so.6`、`libgcc_s.so.1`、`libpthread.so.0`、`libc.so.6`、`ld-linux.so.3`。GNU_RELRO、BIND_NOW、非执行栈及 4 KiB LOAD 对齐一致。两组都没有 RELR。动态重定位各 8,470 条，类型数分别为 RELATIVE 8,164、JUMP_SLOT 280、ABS32 19、GLOB_DAT 7。 [OFF readelf](../../PUBLIC_ARCHIVE.md) · [ON readelf](../../PUBLIC_ARCHIVE.md) · [静态比较](evidence/audit/abi-contract-match.json)
- 三次单线程链接的 wall 中位数为 70.957→72.966 ms，最大 Peak RSS 为 141,332→141,640 KiB。六次均在冻结预算内，统计量只反映当前主机、固定输入和一致诊断开关下的链接开销。实际运行、strip 后 RPM 和镜像体积仍为 `UNKNOWN`。 [逐次收据](evidence/links/) · [对照 TSV](FFMPEG_CDSORT_COMPARISON.tsv)
