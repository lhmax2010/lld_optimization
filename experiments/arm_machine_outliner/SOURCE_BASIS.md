# LLVM 22.1.8 Machine Outliner 源码依据

版本锚点：上游 `llvmorg-22.1.8`。本目录 `source/manifest.json` 保存所读文件 URL、SHA-256 和字节数；本地 Tizen SRPM 的 `evidence/llvm-source/provenance.json` 证实发行包包含 `llvm-22.1.8.tar.gz`。已保存的 Tizen `1334c36-to-61ef5d3.diff` 和 BOLT patch 中没有 `outliner` 命中；这不能证明其它后续下游补丁也未改变行为。

| 结论 | 22.1.8 具体源码 |
|---|---|
| Clang `-moutline` 对 ARM/Thumb/AArch64 向 codegen 传 `-enable-machine-outliner`；`-mno-outline` 传 `=never`，LTO 情况走 plugin option | [CommonArgs.cpp L2924–2954](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/clang/lib/Driver/ToolChains/CommonArgs.cpp#L2924-L2954)，调用点 [Clang.cpp L7979](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/clang/lib/Driver/ToolChains/Clang.cpp#L7979)、[CommonArgs.cpp L1337](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/clang/lib/Driver/ToolChains/CommonArgs.cpp#L1337) |
| 两后端声明支持及可运行默认模式 | [ARMTargetMachine.cpp L192–194](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Target/ARM/ARMTargetMachine.cpp#L192-L194)、[AArch64TargetMachine.cpp L393–397](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Target/AArch64/AArch64TargetMachine.cpp#L393-L397) |
| 非 `-O0` 时可加 pass；默认模式按每函数目标策略过滤 | [TargetPassConfig.cpp L133–148, L1240–1245](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/CodeGen/TargetPassConfig.cpp#L1240-L1245)、[MachineOutliner.cpp L1279–1290](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/CodeGen/MachineOutliner.cpp#L1279-L1290) |
| ARM 默认只选 M-profile 且有 `minsize` 的函数；Thumb-1 不支持提取 | [ARMBaseInstrInfo.cpp L6516–6519](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Target/ARM/ARMBaseInstrInfo.cpp#L6516-L6519)、[L6068–6087](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Target/ARM/ARMBaseInstrInfo.cpp#L6068-L6087) |
| AArch64 默认只选 `minsize` 函数 | [AArch64InstrInfo.cpp L10929–10933](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Target/AArch64/AArch64InstrInfo.cpp#L10929-L10933) |
| Clang 区分 `-Os` 与 `-Oz` 的 size level 1/2 | [CompilerInvocation.cpp L2711–2725](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/clang/lib/Frontend/CompilerInvocation.cpp#L2711-L2725) |
| ARM 调用成本考虑 LR、栈保存；禁止 PIC 标签、IT 状态、CFI 等不安全指令 | [ARMBaseInstrInfo.cpp L5649–5677](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Target/ARM/ARMBaseInstrInfo.cpp#L5649-L5677)、[L6140–6282](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Target/ARM/ARMBaseInstrInfo.cpp#L6140-L6282)、[L6451–6513](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Target/ARM/ARMBaseInstrInfo.cpp#L6451-L6513) |
| 提取后的复制指令清除原 DebugLoc，另生成 outlined 函数调试条目；带有 CFI 保存/恢复逻辑 | [MachineOutliner.cpp L959–1015](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/CodeGen/MachineOutliner.cpp#L959-L1015)、[ARMBaseInstrInfo.cpp L6291–6376](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Target/ARM/ARMBaseInstrInfo.cpp#L6291-L6376) |
| 默认不从 `linkonce_odr` 提取，除非另开隐藏开关；按预期字节收益排序与过滤 | [MachineOutliner.cpp L123–132, L1044–1109](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/CodeGen/MachineOutliner.cpp#L1044-L1109) |

`-moutline` 是机器指令序列提取；`-moutline-atomics` 是另一项 AArch64 原子操作功能，不能混用。上游在线文档可能指向更新的 `main`；本研究以上述 22.1.8 tag 源码为准。
