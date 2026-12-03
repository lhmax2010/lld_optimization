# D1：RELRO 私有脏页归因（有界只读调查）

**结论：Chromium impl 是已证实的最高 RELRO 私有脏页热点；目前没有证据支持一个不改变 Tizen C++ ABI、可安全全局启用的 LLVM/LLD 优化。** 将 `libchromium-impl.so` 的同哈希符号化布局移交组件 owner；本轮停止 Toolchain Patch。未连接设备、重编译、修改 LLVM/Chromium 或更新旧实验。此报告只使用 G0 原始快照与已经保存的 ELF。

## 证据边界和计算方法

G0 设备是 `tizen-unified-toolchain_20261127.023012_tizen-headed-armv7l`，4 KiB 页，三轮 Idle 同一 boot。仅分析 G0 SHA-256 与保存的旧镜像 ELF **逐字节相同**、且本地有完整 ELF 样本的 Chromium impl、V8、Node。三个文件 SHA 见 [成本表](cost-attribution.csv)，均经本脚本与 G0 inventory 再次比对。`libcrypto.so.3`、`libstdc++.so`、libc 等虽有较高 G0 Private Dirty，但设备哈希与现有 ELF 不同；它们的 RELRO 节、重定位类型和页数一律 **UNKNOWN**，见 [候选排序](candidate-ranking.csv)。

[分析脚本](analyze.py)直接解析 ELF32 little-endian ARM 的 `SHT_REL`/`SHT_RELA`、`PT_GNU_RELRO`、节头和已定义动态符号，按 `r_offset // 4096` 建立**每文件唯一的 RELRO 页集合**。`R_ARM_RELATIVE=23`，ARM32 REL 的 addend 隐含在目标字节中；本轮只归因目标位置，不把 addend 或指针值猜成符号类型。每页记录所有类别；一页若含多类别，列为 `mixed`，不会分别计入各类别可独占页。跨进程不以映射人数乘 PSS；三个目标在 G0 每轮各只有一个映射进程，且是不同文件，彼此页面不重合。

从 G0 `smaps` 只匹配设备号/inode/路径与 **PT_GNU_RELRO 对齐文件偏移及长度完全一致** 的 `r--p` VMA，取三轮 Private Dirty 中位数。它是已测 VMA 成本；静态重定位页集合是可能触碰的页，不是逐页脏化因果证明。G0 没有 pagemap/soft-dirty 写入来源，亦无页面内容归属。原 G0 的 PID/starttime、`maps`/`smaps` 与 rollup 完整性检查继续有效。

## 实测 RELRO 成本与静态目标页

| 精确匹配 ELF | G0 文件 PSS KiB | 文件 Private Dirty KiB | **RELRO VMA Private Dirty KiB** | RELRO 总页 | 有动态重定位目标的唯一页 | RELRO 内 relative / 其他目标数 | 映射进程 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Chromium impl | 21,840 | 5,808 | **5,048** | 1,266 | **1,262** | 896,051 / 16,720 | 1 |
| V8 | 6,892 | 320 | **236** | 59 | **59** | 24,818 / 11,743 | 1 |
| Node | 3,944 | 172 | **156** | 39 | **39** | 24,615 / 2,248 | 1 |

这三份文件的 RELRO VMA Private Dirty 合计 **5,440 KiB**，仅指 G0 中这三个各映射一次的文件 VMA，不是 System PSS 或可节省内存。三者实测脏页数分别为 1,262/59/39，恰与静态“含重定位目标的唯一页”数相同；这是强一致性证据，仍不能证明每个具体页面只因该类别重定位变脏。Chromium impl 的整个文件 Private Dirty 还有 760 KiB 位于非 RELRO `rw-p` VMA，不能算入 RELRO 成本。每个文件均有 `BIND_NOW`，但不以此取代逐页实测。

`readelf -rW` 独立复核三文件的**全部** R_ARM_RELATIVE 数分别为 933,184、29,111、25,608；与 [G0 Inventory](../system_runtime_memory_hotspots/g0/run_20261203_root/elf-hotspots-top30.csv) 一致。上表只数落在 RELRO 地址范围内的目标，不能混用全部 relative 数。三轮 VMA 原始派生读数见 [g0-relro-vmas.csv](g0-relro-vmas.csv)，逐页去重分类见 [relro-pages.csv](relro-pages.csv)。

## 类型归因：已知与 UNKNOWN

| ELF | 类别 | RELRO 重定位位点 | 独占页 | 混合页成员 | 归因强度 |
|---|---|---:|---:|---:|---|
| Chromium impl | `.data.rel.ro`，具体对象 UNKNOWN | 878,578 | 1,225 | 3 | 节确定；vtable/RTTI/函数表/全局数据细分 UNKNOWN |
| Chromium impl | GOT / GOT.PLT | 34,113 | 34 | 0 | 节确定 |
| V8 | `.data.rel.ro`，具体对象 UNKNOWN | 22,384 | 28 | 19 | 节确定 |
| V8 | **已命名 vtable** | 1,497 | **0** | 12 | 动态符号 `_ZTV…` 的已定义对象范围确定；12 页均同时含其他类别 |
| V8 | 已命名全局对象 | 1,641 | 1 | 8 | 仅对象范围确定；其中有 Bytecodes `kOperandSizes`/`kOperandOffsets` 等表，不能据名认定函数指针表 |
| V8 | GOT / GOT.PLT | 11,036 | 11 | 1 | 节确定 |
| Node | `.data.rel.ro`，具体对象 UNKNOWN | 24,034 | 31 | 5 | 节确定 |
| Node | GOT / GOT.PLT | 2,765 | 3 | 1 | 节确定 |

此外 `.init_array`/`.fini_array` 位点在 Chromium impl/V8/Node 分别为 63/3/42，均与别类共页，没有独占页；其余少量已命名全局对象和未识别节详见 [类别 CSV](category-attribution.csv)。本轮**未确认** RTTI、专门的函数指针表或 LLVM 生成的 Lookup Table 的独占页；“未确认”不等于这些对象不存在。三个发布 ELF 均无完整 `.symtab`，动态符号只能覆盖导出或保留的对象。V8 可举证 `_ZTVN2v88internal23RegExpMacroAssemblerARME` 等 vtable，见 [命名证据](named-symbol-evidence.csv)；Chromium impl 的 878,578 个匿名 `.data.rel.ro` 位点不能凭模式猜为 vtable。

按页口径，Chromium impl 的匿名 `.data.rel.ro` **1,225 独占页 × 4 KiB = 4,900 KiB**，V8 28 页=112 KiB，Node 31 页=124 KiB。这只是“若整类目标及其他写入均消失时”的静态宽松上界，不是预计收益；GOT、初始化数组、混合页、运行时写入与 ABI 要求仍可能让页面保持私有。尤其 V8 已命名 vtable 的 12 页独占数为 **0**，单独移除这些 vtable 重定位没有可证的整页回收。类别的 `page_membership` 会重叠，**不得相加**；唯一页数只取 [逐页 CSV](relro-pages.csv) 的并集。

## Link Map 与身份限制

现有本地保存的 `Orderfile/workflow-retained/C-chromium/layout.map`（未随本报告推送）的 `receipt.json` 将它绑定到 `result.elf` SHA-256 `1bfb0ccbbb8c8e1fd5ceff34eb669f27af9d0eda4ded5669815ce75dcd989f08`；G0 Chromium impl SHA 为 `a9bfe6fd…`. 这是不同产物，地址/节布局不能移植到当前设备 ELF。其他历史同名 Link Map 也未证实与当前 G0 文件同哈希。报告因此只用节与可验证的动态符号，未假装拥有 Chromium 的完整符号或同版本布局。

## LLVM 22.1.8 的两个候选边界

1. **ARM32 Relative Lookup Table：当前原生路径不适用。** LLVM 22.1.8 的 [`BasicTTIImpl::shouldBuildRelLookupTables`](https://raw.githubusercontent.com/llvm/llvm-project/llvmorg-22.1.8/llvm/include/llvm/CodeGen/BasicTTIImpl.h) 要求 PIC、非 Medium/Large code model，并在 `!TargetTriple.isArch64Bit()` 时直接返回 false；同版本 [`ARMTTIImpl`](https://raw.githubusercontent.com/llvm/llvm-project/llvmorg-22.1.8/llvm/lib/Target/ARM/ARMTargetTransformInfo.h) 没有覆盖此判定。因此 Tizen ARMv7l 不能只靠现有开关启用这一变换。它针对编译器生成的查找表，不等同于当前匿名 `.data.rel.ro` 的任意指针表；没有精确 IR/符号证据就不能宣称可消除上述 1,225 页。修改 ARM32 判定需验证偏移表示、范围溢出、code model、链接与异常路径；本轮不开发。
2. **Relative Vtables：不符合 ABI 不变约束。** Clang 22.1.8 的 [`TargetCXXABI::usesRelativeVTables`](https://raw.githubusercontent.com/llvm/llvm-project/llvmorg-22.1.8/clang/include/clang/Basic/TargetCXXABI.h) 仅对 Fuchsia 默认启用；[`CompilerInvocation.cpp`](https://raw.githubusercontent.com/llvm/llvm-project/llvmorg-22.1.8/clang/lib/Frontend/CompilerInvocation.cpp) 将 `-fexperimental-relative-c++-abi-vtables` 作为显式选项。Clang [命令行文档](https://clang.llvm.org/docs/ClangCommandLineReference.html)称其使用实验性的 C++ 类 ABI；[LLVM 设计说明](https://llvm.org/devmtg/2021-11/slides/2021-RelativeVTablesinC.pdf)展示 vtable 项由绝对指针变为相对偏移。对已有 Tizen C++ DSO、插件、RTTI、`dynamic_cast`、异常和跨库虚调用不能全局切换；需完整 ABI 域一致性与组件 owner 控制。它也不能被当作本轮的 ABI 安全修复。

这是基于上游 22.1.8 标记源码的边界；本轮没有重建下游 LLVM 或证明其全部补丁对这两个分支没有修改。下游行为若要升级为已证实，需对实际 Tizen LLVM 源码和编译 argv 做有界核对。RELR 只压缩重定位**元数据**，不会消除既有目标页写入；此前 geocoding 真机 Pilot 的 Private Dirty 未变，与此边界一致，但不能外推到 Chromium 的绝对数值。

## 决策、移交与停止条件

- **优先移交 Chromium owner**：提供与设备 SHA `a9bfe6fd…` 精确匹配的未剥离 ELF/调试符号、最终 Link Map、对象到节/重定位映射与构建 argv。先定位匿名 `.data.rel.ro` 的大表是否为内部私有数据，核对外部可见 ABI、插件、序列化/内存布局依赖；再考虑组件级相对索引/偏移或只读数据布局 A/B。若文件哈希、符号或输入身份不一致，继续标 UNKNOWN。
- V8 仅把已命名 vtable 作为**可解释的位点**移交；12 页全是混合页，没有独立可回收页证据。Node 次之。
- 高映射数的 `libcrypto`、`libstdc++`、`libgio` 等先取得与 G0 设备精确匹配的 ELF；现有旧 ELF 不能用于 RELRO 成本归因。对 14/45/41 个映射进程不能把 Shared Clean 或单文件 PSS 简单乘人数。
- **本轮停止**：不提交 LLD/Clang Patch，不全局启用 Relative Vtables，不为 ARM32 Relative Lookup Table 改 guard，不做 COW/Layout 复活实验。若同哈希符号化材料仍缺失，就保留当前静态上界与 owner 移交；不把未知对象名称变成伪精确收益。

### 复核命令

```bash
python3 -B experiments/relro_private_dirty_attribution/analyze.py
readelf -lW experiments/quickbuild_image_validation/p0/samples/baseline/18760-libchromium-impl.so
readelf -SW experiments/quickbuild_image_validation/p0/samples/baseline/18760-libchromium-impl.so
readelf -rW experiments/quickbuild_image_validation/p0/samples/baseline/18760-libchromium-impl.so | awk '$3=="R_ARM_RELATIVE"{r++} $3~/^R_ARM_/{a++} END{print r,a}'
readelf -Ws experiments/quickbuild_image_validation/p0/samples/baseline/18762-libv8.so | rg '_ZTV|_ZTI'
```

脚本输出 [成本归因](cost-attribution.csv)、[类别归因](category-attribution.csv)、[逐页去重](relro-pages.csv)、[G0 VMA](g0-relro-vmas.csv)、[候选排序](candidate-ranking.csv)及 [JSON 汇总](analysis-summary.json)。原 G0 原始快照和上述 Orderfile retained Map 留在本地已保存目录，本轮未修改；公开仓库只保留其 SHA-256 与身份结论。[证据哈希清单](EVIDENCE_SHA256.txt)固定输入与输出身份。
