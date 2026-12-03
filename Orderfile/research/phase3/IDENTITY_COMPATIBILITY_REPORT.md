# Phase 3.2b-1R · FFmpeg Function Identity Compatibility

**验收建议为 PASS_WITH_OPEN_ISSUES。** 仅在 Temporal Training 侧对齐内部符号命名和 TU 哈希路径，完整 trace 的唯一精确匹配升至 **199/203（98.03%）**，首帧前升至 **158/162（97.53%）**。两组已知训练函数字节覆盖也通过原 90% 门槛。**E0 为 CONDITIONAL GO，E1 在 E0 通过后为 CONDITIONAL GO，F0 保持 HOLD。** [对照 TSV](IDENTITY_COMPATIBILITY_COMPARISON.tsv)

## 名称及哈希机制

Clang 22.1.8 启用 `-funique-internal-linkage-names` 后，读取 IR module 的 source filename，按 `MacroPrefixMap` 替换开头路径，再对该字符串计算完整 128 位 MD5，将十六进制结果作为无符号整数转换为十进制。符合条件的内部函数经 Itanium 修饰，追加 `.__uniq.<十进制MD5>`。参数类型参与基本修饰名。无原型 C 函数与普通外部 C 函数的处理不同。IRPGO 的文件前缀和 linkage name 是两部分，按文件前缀做归一化无法弥补 linkage name 差异。 [CodeGen 哈希路径](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/clang/lib/CodeGen/CodeGenModule.cpp#L508-L518) · [名称生成](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/clang/lib/CodeGen/CodeGenModule.cpp#L2039-L2093) · [MD5 实现](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/include/llvm/ProfileData/SampleProf.h#L1717-L1728) · [IRPGO 名称拆解](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/ProfileData/InstrProf.cpp#L444-L449)

四组同 TU 小探针测得，单开命名开关时哈希输入为 `src/libavcodec/hash_probe.c`，增加 `-fdebug-prefix-map=src/=` 不改变该后缀。换成 `-fmacro-prefix-map=src/=` 时，计算路径为 `libavcodec/hash_probe.c`。IR 打印的 source filename 仍带 `src/`。实际 `h264_decode_frame` 的训练和 Release ET_REL 符号均为 `_ZL17h264_decode_frameP14AVCodecContextP7AVFramePiP8AVPacket.__uniq.54001675392341311252363326911312447615`，其后缀与 `MD5("libavcodec/h264dec.c")` 的十进制值一致。93 个重编 TU 中 38 个存在可观察的带后缀训练函数，38 个均吻合计算值。35 个同时在 Release 对象观察到相同后缀。 [探针及哈希](evidence/3.2b1r/prefix-probe.tsv) · [逐 TU 证据](evidence/3.2b1r/tu-hashes.tsv)

## 最小重建与采集

复用 3.2b-1 已有基线、FFmpeg 8.0.1 源码、目标 SDK、H.264 配置、阶段标记、解码 launcher 和两份公开 FATE 输入。候选只增加 `-funique-internal-linkage-names -fmacro-prefix-map=src/=`，重编原构建的 93 个 C 对象，沿用 17 个其余直接对象、原 `libavutil` 和配置头，只重链训练 `libavcodec`。候选与基线的 Clang 展开 LLD argv 一致。既有 R-A1 ELF、Map 和 363 个 AutoFDO Release ET_REL 只读核验。重建耗时 80.99 秒，峰值 RSS 286,596 KiB。 [重建输入与命令](evidence/3.2b1r/rebuild-receipt.json) · [链接比较](evidence/3.2b1r/link-equality.json) · [资源](evidence/3.2b1r/rebuild.resources.txt)

两场景分别复跑两次，100 帧和 17 帧的 I420 与原 oracle 逐字节一致。四个完整 trace 的 DSO Build ID、200/185 项长度和阶段标记顺序通过核验。同场景重复的 profraw 哈希一致，固定输入顺序的 merge 和 order 也逐字节一致。启动窗口仍以首次输出帧标记为界。 [采集回执](evidence/3.2b1r/profile-receipt.json) · [运行命令](evidence/3.2b1r/collect.log.txt) · [实际 profile 与 trace](evidence/3.2b1r/profiles/)

## 覆盖与剩余差异

| 指标 | 完整基线 → 对齐 | 首帧前基线 → 对齐 |
| --- | ---: | ---: |
| 唯一精确名 | 123/203 → **199/203** | 110/162 → **158/162** |
| Root 任意命中 / 其中唯一 | 123/123 → **199/198** | 110/110 → **158/157** |
| 唯一同源 TU | 120 → **155** | 108 → **135** |
| 已知训练函数字节覆盖 | 79.14% → **98.38%** | 79.74% → **98.71%** |
| 同源 Release 字节并集 | 120,632 → **147,404 B**（.text 的 4.37%） | 118,520 → **144,176 B**（4.27%） |
| 精确命中但唯一同源证据不足 | 3 → **44** | 2 → **23** |
| 训练 ELF 中大小 UNKNOWN | 42 → **42** | 22 → **22** |
| 精确与 Root 均未命中 | 80 → **4** | 52 → **4** |

比较以非 marker 身份为分母。字节覆盖使用训练 ELF 已知可绑定函数区间的并集，完整和首帧前分母分别为 284,088 B、277,896 B。Release .text 的 3,372,792 B 单独作为范围分母。Validator v0 核对原始 ELF 精确名。对于 Map 中被显示为 demangled 名的函数，离线证据另外用锁定 ET_REL 中的完整名、输入节及节内偏移绑定 Map 行与 Release ELF 地址，再结合训练 DWARF 源路径确认同 TU。字节覆盖以此项为依据。ISD 与实际布局生效仍为 UNKNOWN。 [名字与字节证据](evidence/3.2b1r/mapping/) · [复验](evidence/3.2b1r/REPLAY.md)

- **四个剩余未命中**是 `codec_parameters_reset`、`codec_parameters_copy_side_data`、`init_dequant_tables` 和 `vlc_common_init`。锁定 Release ET_REL 的 DWARF 有对应 inline instance，且没有可排序的独立同名定义。证据只覆盖现有内联实例及独立定义缺失，未归因到特定 AutoFDO 优化决策。重写这些名字不能补出独立节。 [逐项归因](evidence/3.2b1r/mapping/aligned-canonical-attribution.tsv)
- **一个 Root 指向两个不同 TU。** `fill_decode_caches` 的 CAVLC 完整名出现在训练 trace 中。Release 的 CABAC 和 CAVLC 对象都含该函数，各有独立节和不同 `.__uniq.`。剥离后缀会把它们合并为一个 Root。原生 BP 如用这两个符号作有效节代表，就会把两个输入节纳入该 Root 的候选集合。其真正选择及排序效果仍为 UNKNOWN。 [Root 冲突](evidence/3.2b1r/root-collision.tsv) · [LLVM Root 规则](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/Common/Utils.cpp#L17-L22) · [BP 候选处理](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/include/lld/Common/BPSectionOrdererBase.inc#L185-L214)

**这组固定 Release 通过显式路径的命名与字节门禁，无需外部 Identity Mapping。** 四个 inline-only 身份无独立节，F0 的跨 TU 冲突来自 Native Root 去除区分信息。两者均不能通过外部替换完整名直接消除。

## 多线程 timestamp 静态风险

ARM32 Compiler-RT 对 64 位函数槽进行普通读取与写入，并对 DSO 内共享的 32 位时钟执行非原子自增。不同线程可读到同一时钟值，同一函数也可能被两个线程同时视为首次访问，导致重号、丢失更新或首次值被覆盖。ARM32 探针读写缺少原子及同步保证。读取器收集非 sentinel 的 `(timestamp, NameRef)` 后排序，同号时二级键决定顺序，无法恢复线程间真实先后。LLVM 的原子 profile 计数选项作用于计数增量路径，时间戳仍调用 runtime hook。3.2b-1 的双线程输出证明顺序不可复现，实际差异中调度和数据竞争的占比为 UNKNOWN。本轮训练和拟议布局输入均限定为单线程。 [Runtime](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/compiler-rt/lib/profile/InstrProfiling.c#L21-L27) · [插桩与原子计数分支](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Transforms/Instrumentation/InstrProfiling.cpp#L1177-L1200) · [读取与排序](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/ProfileData/InstrProfReader.cpp#L483-L498) · [既有 ARM 反汇编](evidence/3.2b1/timestamp-disassembly.txt)

## E0 / E1 / F0 准入

| 路径 | 建议 | 准入条件 |
| --- | --- | --- |
| E0 | **CONDITIONAL GO** | 原 90% 精确名和已知字节门槛通过。待授权后冻结采用完整精确 Release 名的派生名单，排除四个 PoC marker 和四个无独立定义的身份，再按原计划验 .text、Thunk、ABI 和实际节序。 |
| E1 | **CONDITIONAL GO，待 E0 通过** | 与 E0 复用相同名单、Release 输入和控制变量，只切换 residual CDSort。 |
| F0 | **HOLD** | Root 唯一命中比例超过 90%，但 CAVLC 与未观测 CABAC 的跨 TU 扩展仍需独立核定节代表资格及可接受的实验影响。 |

结论限于训练侧命名兼容性、QEMU 功能和离线证据。实机 FFmpeg A/B 保持 HOLD。 [Phase 3 布局门禁](../phase2/PHASE3_EXECUTION_PLAN.md)
