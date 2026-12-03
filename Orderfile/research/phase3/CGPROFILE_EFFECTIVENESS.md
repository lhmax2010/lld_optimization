# FFmpeg libavcodec 的 CGProfile 生效证据

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**结论。** 在同一组已消费 AutoFDO 的 ARMv7l 对象上，LLD 22.1.8 的 `cdsort` 改变了最终节序。87 条有向节对的加权中点距离下降 77.63%。确认的静态变化来自链接策略。该图的权重是编译器在 SampleUse 后写到 ELF 的估计。真实执行时调用频次和 callsite 地址为 `UNKNOWN`。 [G0 输入锁](evidence/g0/link-input-lock.json) · [加权边实物](evidence/audit/weighted-edges.tsv)

## 完整对象范围和解析

| 输入范围或分类 | 数量 | 权重 | 证据 |
|---|---:|---:|---|
| 纳入扫描的 ET_REL | 379 | — | 363 个 libavcodec 对象、4 个 CRT、12 个实际提取的 libgcc members。两组 `--trace` 与依赖清单一致。 |
| 含有效 CGProfile 的 ET_REL | 19 | 1,554 | 152 条 raw 记录、304 条 `R_ARM_NONE`，ARM REL。其余 360 个对象均无 CGProfile。无无效或缺后端对象。 |
| 两端为 live、不同节、同 `.text` ISD、正权重 | 87 条 / 87 对 | 1,306 | 239 个 raw endpoint 实例有 live 映射，其中这些记录的两个端点皆 live。聚合键是有向的 Map input section。 |
| 目标解析至共享库 | 65 条 | 248 | 同名最终 `.dynsym` UND 与实际用到的 DSO 导出共同证实映射。它们不参与同一个 DSO 的节排序。 |
| 零权、自边、跨输出、跨 ISD 或未解析记录 | 0 条 | 0 | 本次完整输入的派生分类，两个 ELF 独立映射后交叉一致。 |

Phase 2 的 89 条来自八个预选对象，包含 libavutil 的四个对象。本轮控制中 libavutil 是已链接的共享库，重新链接的目标只有 libavcodec。样本数和权重分母应使用本轮完整的闭包。 [对象清单](evidence/audit/cgprofile-objects.tsv) · [归档成员](evidence/audit/archive-members.json) · [R-A2 端点](../../PUBLIC_ARCHIVE.md) · [Validator JSON](../../PUBLIC_ARCHIVE.md)

对每个可定位端点，证据链包括原始符号索引、实际定义对象和输入节、唯一 Map 行、最终 ELF 中精确符号及地址。全局引用只有在已链接的对象中能唯一对应到这些实物时才认定为有效。两个隐式 GNU 脚本为 `libc.so`、`libgcc_s.so`，内容仅用于选择库和输出格式。版本脚本用于版本控制，找不到 SECTIONS 或额外排序规则。按 22.1.8 的默认 `.text.*` 归并和 orphan 规则推导同一 `.text` ISD。Map 不存 ISD 编号。 [脚本原文](../../PUBLIC_ARCHIVE.md) · [ISD 推导收据](../../PUBLIC_ARCHIVE.md) · [LinkerScript.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/LinkerScript.cpp#L77) · [OutputSections.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/OutputSections.cpp#L105)

## 生效对照和统计口径

- **生效。** LLD 的 `none` 跳过对象图读取。ON 无文本图覆盖，使用对象记录。两组展开 argv 只相差 `--call-graph-profile-sort`。94 个有效端点节的相对次序变化，87 对中有 83 对的中点距离变化，62 对变近、21 对变远。相邻节对由 13 增至 35。权重 121 的 `loop_filter → ff_h264_filter_mb_fast` 从 153,828 B 降至 1,744 B。权重最高的 324 边 `ff_h264_decode_mb_cabac → get_cabac_noinline` 从 20,516 B 增至 63,236 B。 [Driver.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Driver.cpp#L3510) · [逐边数据](evidence/audit/weighted-edges.tsv)
- **加权距离。** 以有效边权重乘 `|caller 节地址 + ceil(节大小 / 2) − callee 节地址|`，再除固定分母 1,306，与 LLD CDSort 对未知 callsite 的中点代理一致。总量 197,195,230→44,118,446 B×weight。起点到起点的独立口径也下降，均值 160,144.92→29,718.92 B。 [CallGraphSort.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/CallGraphSort.cpp#L299) · [量化 JSON](evidence/audit/graph-metrics.json)
- **热点页。** 固定对 87 对按权重降序、同权重按对象及节标识排序，取覆盖至少 80% 有效权重的最短前缀。12 对、权重 1,060、16 个不重复输入节共 93,442 B。根据两组实际 ELF PT_LOAD，对相同节范围的 VA/file 页分别求并集。4 KiB 均为 31→26，64 KiB 均为 6→3。这是与图权重绑定的静态 footprint。启动阶段实际访问页面、缺页和代码 RSS 为 `UNKNOWN`。 [页与权重](evidence/audit/graph-metrics.json)

Validator v0 必需名单输入。离线用 140 个图端点名字作探针，并在两组得到 106 个精确定义和 34 个 UND。探针未传给链接器，显式顺序符合度不适用。Validator 报表未给实际内部 CDSort rank。排序因果由输入相同、唯一 argv 差异、共同可证实的图和两张最终 Map 的位移独立验证。Validator 用的 argv 仅将 ELF 和 Map 的输出路径重绑定到归档文件，原始 argv、路径映射、输出 SHA256 均可核对。 [OFF 归档绑定](evidence/audit/R-A1/archive-binding.json) · [ON 归档绑定](evidence/audit/R-A2/archive-binding.json) · [ON 重放哈希](evidence/audit/R-A2/validator-repeat.sha256.json)
