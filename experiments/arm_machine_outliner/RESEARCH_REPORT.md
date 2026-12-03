# LLVM ARM Machine Outliner 轻量化研究

日期：2026-12-02。范围：LLVM/Clang 22.1.8 的 ARMv7-A Thumb-2 与 AArch64 ELF，现有 Tizen 编译日志和第一阶段 ELF Inventory。**本轮只读研究与实验设计；未构建 A/B、未测得优化收益、未连接设备、未触发 QuickBuild。**

## 结论

**值得做目标级 opt-in 实验，不应全局开启。** 22.1.8 已有原生 `-moutline`，无需修改 LLVM 源码。ARMv7-A Thumb-2 后端支持提取，但其*默认*筛选条件是 M-profile 且 `minsize`，因此当前 ARMv7-A `-Os` 常规函数不会因默认路径被提取。AArch64 默认只选有 `minsize` 的函数；普通 `-Os` 不等于 `minsize`。显式 `-moutline` 对 ARM/Thumb/AArch64 走 `-enable-machine-outliner`，绕过上述目标默认筛选，同时保留合法性与成本判断。[源码依据](SOURCE_BASIS.md)。

已核查的 LWE、gRPC、nsjail ARMv7l 日志均无 `-moutline`、`-mno-outline` 或 `enable-machine-outliner` 字符串。LWE/gRPC 的 RPM/CMake 配置呈现 `-Os`，LWE 部分目标另有 `-O2 -flto -Os ... -fno-lto`，必须以最终每目标命令判定；nsjail 部分实际编译行同时出现 `-Os` 与后置 `-O2`，有效优化等级不能简单按 RPM 宏称为 `-Os`。这些证据与源码共同说明**当前 ARMv7-A 的普通构建没有默认机器码提取**；是否有个别 `minsize`、内联汇编、特殊 target override 及后续下游 patch，需要 IR/MIR 或完整最终 argv 才能逐函数确认，状态为 **UNKNOWN**。没有从 ELF 特征反推编译选项。

## 支持、默认行为与架构边界

| 范围 | 源码支持 | 默认路径 | 显式参数 | 主要限制 |
|---|---|---|---|---|
| ARMv7-A Thumb-2 ELF | ARM 后端启用 pass | `shouldOutlineFromFunctionByDefault = isMClass && hasMinSize`；ARMv7-A 不满足 M-class | `-moutline`，Clang 转为 `-mllvm -enable-machine-outliner` | Thumb-1-only 函数跳过；命名 section、`linkonce_odr` 默认跳过；PIC label、IT、CFI、LR/PC 及不安全 SP 操作受限 |
| AArch64 ELF | AArch64 后端启用 pass | 只选 `minsize` 函数；一般 `-Os` 函数不符合 | 同上 | 命名 section、`linkonce_odr`、red zone、streaming mode、Windows CFI 情况受限 |
| `-O0` | pass 调度条件不满足 | 不运行 | `-moutline` 也不应被当作可绕过 `-O0` 的保证 | 实验需保留原优化等级 |

Clang 同时有 `-mno-outline`，向 LLVM 传 `-enable-machine-outliner=never`；`-moutline-atomics` 是 AArch64 原子操作选项，不能用作本实验开关。`-moutline` 是**编译期**代码生成选项，不是 LLD 的链接节排序/折叠选项；若目标用 LTO，还需验证 linker plugin 收到同一开关。本轮建议的 LWE 目标现有构建显式 `-fno-lto`，从非 LTO 路径开始。[Driver 源码](SOURCE_BASIS.md)。

Machine Outliner 在同一 codegen module 中寻找重复机器指令序列，以额外调用/共享 helper 换取代码节省；它不是跨已编译 `.o` 的全局去重。预计收益由重复序列、候选次数、调用与 LR/栈保存成本、链接/对齐及最终压缩率决定，**不能从 `.text` 大小直接推算**。默认不处理 `linkonce_odr`，对模板密集 C++ 包尤其可能限制收益。成本模型本身不保证运行时热点无回退。

## 现有 Tizen 证据

下表的 `.text` 来自 `reports/elf-inventory.csv` 的 2026-11-20 headed ARMv7l 镜像，作为**待测代码池**，不是可节省字节数。[摘录](evidence/candidate-text.csv)和[源清单哈希](evidence/inventory-source.json)一并保存。日志来自 QuickBuild 1246354 的成功 ARMv7l 包子任务（编译设置与发布版不能无条件等同）。原始日志 SHA 及行号摘要见 [flag-summary.json](evidence/flag-summary.json)。

| 包/目标 ELF | 镜像 `.text` | 编译证据 | 当前 outliner 判断 |
|---|---:|---|---|
| LWE common `liblightweight-web-engine.common-impl.so` | 6,428,908 B | LWE 日志 982、984、1077、1168–1175 行有 `-Os` 配置；无显式 outliner。此前本地 GBS A/B 固定了 SRPM、441 依赖及 3,732 对象/归档，可复用隔离构建流程。 | ARMv7-A 默认不提取；实际逐函数结果 UNKNOWN |
| gRPC `libgrpc.so.51.0.0` | 3,419,268 B | gRPC 日志 293、295、320 行有 `-Os` 和 Clang CMake 配置，2806–2807 行确认 `grpc` 目标成功；无显式 outliner。 | ARMv7-A 默认不提取；本地可比 Baseline 尚未建立 |
| gRPC `libgrpc_unsecure.so.51.0.0` | 2,548,480 B | 同包另一个链接目标；本次不同时改它 | 仅说明包内存在更多代码，不纳入首个单变量目标 |
| nsjail `/usr/bin/nsjail` | 138,744 B | 日志有 `-Os ... -O2` 编译行；已有可复用 GBS A/B。 | `.text` 小、涉及安全功能，暂不优先 |
| libgeocoding `libgeocoding.so.7.0` | 5,460 B | 文件大小主要由重定位/只读数据构成 | 不适合机器码提取优先实验 |

LWE 和 gRPC 的目标大小提供了值得筛选重复机器码的理由，**不是重复序列的实证**。gRPC 源码/依赖、最终编译 argv 的可重现性尚需前置锁定，不能直接开启该包的 Candidate。

## 与已有 GC、Safe ICF、RELR 的关系

- **GC Sections：** GC 在链接时删除不可达输入节；outliner 在代码生成时把多处序列变成调用与一个 helper。helper 的引用和函数布局会改变 GC 的最终结果，两者收益不可简单相加。必须保持 Baseline/Candidate 既有 GC 参数一致。
- **Safe ICF：** ICF 折叠整个等价的可执行输入节；outliner 共享函数*内部*片段。增加 helper 与调用重定位可能改变 ICF 等价类，也可能与已有折叠收益重叠。需保存 ICF 报告和最终 map，而不是只计新 helper。
- **RELR：** RELR 压缩动态相对重定位元数据，outliner 主要改变代码。新增 PC 相对调用通常不直接形成 `R_ARM_RELATIVE`，但辅助数据、展开表和布局可能改变；逐项检查 `.rel.dyn/.relr.dyn` 与 decoded targets，不能假设完全不变。双方保持现有 RELR 状态一致。

## 功能、性能及可调试性风险

ARM 成本模型区分尾调用、thunk、LR 可用/寄存器保存/栈保存等路径。新调用可能增加分支、预测压力、指令 cache miss、栈操作及热点时延；即使 `.text` 缩小，工作集也可能恶化。ARM 源码屏蔽 Thumb-1-only、命名 section 和若干 PIC/IT/CFI 指令，并为 LR 的栈或寄存器保存构造 CFI，但这**不证明 ARM EHABI 异常展开在目标库的所有路径都正确**。需检查 `.ARM.exidx/.ARM.extab`、`readelf --unwind` 和 C++/C 异常、signal unwind、backtrace。AArch64 也需检查 `.eh_frame`、CFI/回溯和可用时的 PAC/BTI 属性。

源码明确在复制到 outlined helper 时清除原指令的 `DebugLoc`，再为 helper 生成调试条目。源码行级单步、采样调用栈归属和 profiler 符号化可能改变；保留/比对 debuginfo，不能把不变的动态 ABI 误当成调试体验不变。导出符号与 SONAME 预期不变，但必须实查。相关源码行见 [SOURCE_BASIS.md](SOURCE_BASIS.md)。

## 推荐实施与停止条件

第一包选 LWE common 主目标，复用已固定的 GBS 输入，Candidate 只追加目标级 **`-moutline`**。第二包仅在 gRPC 同源 SRPM、依赖及实际 argv 可固定后执行，且只修改 `grpc` 目标。详细构建命令证据、测量矩阵、回归及回滚见 [EXPERIMENT_PLAN.md](EXPERIMENT_PLAN.md)。不建议为此改 LLVM 源码或全局 RPM 宏，不启动 QuickBuild。

首个实验的判定先看实际 cc1 是否收到开关、有无 outlined helper、`.text`/ELF/RPM 是否真实减小，同时测构建时间、峰值 RSS、ABI/安全和 ARM unwind。若无实际提取或无可确认净体积收益，停止扩展；若有任何链接、异常展开、功能、安全或热点性能问题，回退 Candidate 并停止推广。未经真实设备测量，运行时 PSS 和性能均为 **NOT_TESTED**。本研究没有提出或宣称任何百分比收益。

## 复核命令与限制

```sh
rg -n 'setMachineOutliner|setSupportsDefaultOutlining|shouldOutlineFromFunctionByDefault' experiments/arm_machine_outliner/source/llvm__lib__Target__{ARM,AArch64}__*.cpp
rg -n 'addMachineOutlinerArgs|OPT_moutline|OPT_mno_outline' experiments/arm_machine_outliner/source/clang__lib__Driver__ToolChains__{Clang,CommonArgs}.cpp
rg -n 'EnableMachineOutliner|createMachineOutlinerPass' experiments/arm_machine_outliner/source/llvm__lib__CodeGen__TargetPassConfig.cpp
rg -n --max-columns 220 --max-columns-preview -- '-Os|-Oz|-moutline|enable-machine-outliner' experiments/gc_sections_quickbuild_failure/1246354/armv7l_validation/raw/logs/{grpc,lightweight-web-engine,nsjail}.buildlog.txt
```

源码为上游 `llvmorg-22.1.8` 固定 tag；当前 Tizen clang/LLVM RPM 是否有未保存的后续 downstream 覆盖，及每个目标最终 cc1/pass 轨迹，**UNKNOWN**。本地 native Clang 带 `/emul/...` 动态解释器，宿主机无法直接运行；本轮没有更改宿主设置来补这一项。真正的编译路径需在现有隔离 GBS 中验证。所有新文件仅在本独立目录；原始日志、报告、GBS 配置、Patch 和镜像未修改。
