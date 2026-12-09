# Task F — Global Function Merging：真实 bitcode 机会与成本

**结论：真实 HarfBuzz subset bitcode 确有大量同哈希候选，但当前本地对象代码生成出现明显净增长；不建议扩大到完整 RPM 或平台默认启用。** 这是 LLVM 22.1.8 `GlobalMergeFunctions`/CGData，区别于 LLD ICF 和 Machine Outliner。未重编包、未连接设备。

使用已有 LLVM 22.1.8 `llc`（SHA-256 `a3a2cabef9ae95c69c3067192f678f50d383389ba6b2db083dea44a32ea75404`）和四个已有 ThinLTO bitcode 样本：HarfBuzz subset、RE2 `re2.o`、GStreamer `gst.c.o`、LWE 1.5.11 `libtuv/threadpool.c.o`。输入 SHA-256/字节数与生成结果在 `results.json`。仅做对象代码生成与 `llvm-cgdata --merge/--show`，不链接业务 DSO。

| 实际模块 | `llvm-cgdata --show` 稳定函数图 | 解释 |
|---|---|---|
| HarfBuzz subset 单一 bitcode | 119 个唯一 hash、731 个函数记录、731 个标记 mergeable | 存在真实近似重复结构；731−119=612 是同哈希额外记录数，**不是**可节省函数数或字节数。 |
| RE2 `re2.o` | 4 个唯一 hash、8 个记录/mergeable | 小样本有候选，不代表整包。 |
| GStreamer `gst.c.o` | 空的 indexed CGData（32 B） | 该单模块未给出可评估候选。 |
| LWE `threadpool.c.o` | 空的 indexed CGData（32 B） | 该单模块未给出可评估候选。 |

HarfBuzz 同一输入的控制对比：两侧均使用 `-codegen-data-generate`，唯一变化是 `-enable-global-merge-func`。输出 ARM 对象 `.text` 从 **32,342 B 增至 119,274 B（+86,932 B）**，`.ARM.exidx` 从 **1,280 B 增至 7,128 B（+5,848 B）**；启用侧还生成 `SHF_EXCLUDE` 的 `__llvm_merge` 元数据节。该对象级数字不是最终 DSO/RPM 净变化，链接 GC/ICF 可能改变结果；但它是当前本地路径的明确负向成本，不可用候选个数直接推出净收益。先前仅两函数合成测试也出现 `.text`/EHABI 增量，本轮将其扩展到了真实 bitcode。

源码依据：`llvm/lib/CodeGen/TargetPassConfig.cpp` 的 `-enable-global-merge-func` 为 hidden opt-in；`llvm/lib/CodeGen/GlobalMergeFunctions.cpp` 生成 wrapper/候选图，`__llvm_merge` 用于 CGData 汇总。跨模块合并需要合并 indexed CGData 后再次代码生成或两轮 ThinLTO；本轮没有执行第二轮，故**跨模块净收益、调用开销、地址身份、EHABI 异常语义和真实性能均 UNKNOWN**。

**Go / No-Go：** 对当前直接启用本地 pass 的完整包实验为 **NO-GO**。只有在具体组件的跨模块 CGData 显示足够多、足够大的候选组，并能通过最小最终链接证明扣除 wrapper、EHABI、重定位和性能成本后仍有净收益，才恢复一个受控包级实验；否则保留为研究储备。不能把本轮对象级增长外推为全镜像回退。
