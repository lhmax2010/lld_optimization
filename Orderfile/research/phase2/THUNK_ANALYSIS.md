# Phase 2.2a ARM32 Thunk 分析

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**真实产物结论。** 一条 Thumb-2 range thunk 随 CDSort 消失，独立的 Thumb→ARM interworking thunk 在四组中均保留。两条路径以原始 `R_ARM_THM_JUMP24`、最终目标状态、调用点反汇编、`.text.thunk` map row 和 thunk 指令中的绝对地址互相验证。[输入重定位](../../PUBLIC_ARCHIVE.md) · [逐分支 TSV](evidence/2.2a/audit/thunks.tsv)

## 压力夹具

`range_src` 是一条位于输入节偏移 0 的 Thumb `b.w range_dst`。目标函数带 Thumb 位。两者之间引入一个 16 MiB + 4 KiB 的输入节。对这个固定指令，直接跳转位移按 `target_va − (branch_va + 4)` 算。ARMv7 Thumb-2 `R_ARM_THM_JUMP24` 的范围为 `[-16,777,216, 16,777,216)`。A1/B0 达不到目标，需要经 range thunk。A2/B1 中两个函数相邻，位移为 0，反汇编直接指向目标。[ARM32 range 源码](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Arch/ARM.cpp#L465) · [A1 指令](../../PUBLIC_ARCHIVE.md) · [B1 指令](../../PUBLIC_ARCHIVE.md)

| 组 | range_src 直接位移 B | range thunk | thumb_jump 直接位移 B | interworking thunk |
|---|---:|---:|---:|---:|
| A1 | 16,781,334 | 1 / 10 B | 0 | 1 / 10 B |
| A2 | 0 | 0 | 0 | 1 / 10 B |
| B0 | 16,781,342 | 1 / 10 B | 0 | 1 / 10 B |
| B1 | 0 | 0 | 0 | 1 / 10 B |

`thumb_jump` 使用同类 `b.w` 转移到 ARM 状态的 `arm_target`。目标地址低位为零，位移在范围内。Thumb 分支不能直接执行此状态切换，四组均落到 thunk 的 `movw/movt/bx r12`。审计逐组验证这两条立即数合成目标的原始 `st_value`，并匹配 map 中 10 B thunk 范围。两个 thunk 名可同样含 `ABSLongThunk`，归因依据为原始重定位、状态和位移。[状态规则源码](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Arch/ARM.cpp#L386) · [B1 caller](../../PUBLIC_ARCHIVE.md) · [B1 thunk](../../PUBLIC_ARCHIVE.md)

移除 range thunk 省 10 B，`.text` 对齐空隙再少 2 B。padding 定义为最终 `.text` 半开范围对已映射输入和 synthetic thunk 区间并集的差。ELF 同时少 32 B 的 `.symtab`、35 B 的 `.strtab`，并改变文件尾部对齐，最终少 80 B。`.ARM.exidx` 保持 16 B，静态 unwind 表均可读取。B1 与 B0 的同一对照通过预先冻结的 `.text` / thunk 门禁。[A1 节表](../../PUBLIC_ARCHIVE.md) · [A2 节表](../../PUBLIC_ARCHIVE.md) · [unwind](../../PUBLIC_ARCHIVE.md) · [门禁表](evidence/2.2a/audit/gates.tsv)

## ISD 中插与阈值控制

ARMv7 采用 `0xFD0000 = 16,580,608 B` spacing。中插判断使用 live input section 大小之和与输出节执行标志。原阈值控制打开 ICF 时，3 个字节相同的 4 B marker 在可执行段折叠为 1 个，live 大小比名义值小 8 B。“等于”和“高于 1 B”都落入实际低于阈值。原日志和布局保留。补充控制复用这些对象，仅关闭 ICF，隔离 live size。[第一次折叠原件](../../PUBLIC_ARCHIVE.md) · [补充冻结](../../PUBLIC_ARCHIVE.md)

| 控制 | 实际 live B | `ordered_marker` 位置 |
|---|---:|---|
| 可执行，低于阈值 | 16,580,607 | before_marker 前 |
| 可执行，等于阈值 | 16,580,608 | before_marker 与 bulk_marker 之间 |
| 可执行，高于阈值 | 16,580,609 | before_marker 与 bulk_marker 之间 |
| 非执行，等于阈值 | 16,580,608 | before_marker 前 |

原主夹具的 B0 有显式 pins 中插，A2/B1 则使 range caller/callee 同处有序区域。小 gate 证明当次输入经最终链接的正确性。产品端 thunk 数量、体积、未训练场景与运行时收益仍待测。[Writer 规则](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Writer.cpp#L1222) · [控制结果](evidence/2.2a/audit/controls.json) · [主报告](PHASE2_2A_REPORT.md)
