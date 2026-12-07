# Tizen ARMv7l ThinLTO 轻量化策略收敛

基线：GitHub main `fc883f8`；本轮为已有三包 A/B 的归因研究。结论：**包级 ThinLTO 构建适配已证实，现阶段无值得再做的高价值单参数轻量化实验；不进入平台默认启用。** 本轮没有重建 RPM、修改源码、启动 QuickBuild 或连接设备。新增的两次链接仅用于生成优化备注，旧输入树全程只读，`.text` 与原 ThinLTO 诊断产物相同。

## 1. 实际优化等级

| 源码包 / 目标 | 已记录的前端编译 | bitcode 抽样 | 最终 ThinLTO IR / codegen 等级 | 证据范围 |
|---|---|---|---|---|
| nsjail | 20 条实际编译命令最后为 `-O2`；前面的 `-Os` 被覆盖 | `subproc.o` 的 30 组属性均无 `optsize` | **O2 / 2** | 构建日志、bitcode、链接命令和 LLD 默认路径 |
| libphonenumber | 108 条实际编译命令最后为 `-Os` | `default_map_storage.cc.o` 的 10 组属性均有 `optsize` | **O2 / 2** | 实际 LLD argv 含 `-plugin-opt=O2`；无后置等级覆盖 |
| LWE main engine | common 的 1,391 条 main-engine Ninja 编译命令最后为 `-Os`；第三方对象另行处理 | `StoragePathProvider.cpp.obj` 的 18 组属性中 13 组有 `optsize` | **O2 / 2** | 主引擎响应文件、诊断重链及 LLD 默认路径 |

属性组数量只代表抽样 IR 的属性组，不是函数数量或全包比例。前端 `-Os` 的 `optsize` 信息**保留**，但并不把整个 ThinLTO backend 改成 `-Os`：本版 LLD `Driver.cpp:1462–1468` 的 `--lto-O` 缺省为 2，`Common/Args.cpp:22–23` 将默认 codegen 级别限制到 2–3；`ELF/LTO.cpp:103–106` 传入 LTO 配置，`llvm/lib/LTO/LTOBackend.cpp:310–336` 将 2 映射为 `OptimizationLevel::O2` 并建立 ThinLTO 后端流水线。libphonenumber 实际 LLD 进程记录中也明确有 `-plugin-opt=O2`。链接命令中的 `-Wl,-O1` 是 LLD 常规链接优化设置，**不是** `--lto-O1`。这解释了原始 `-Os` 虽未丢失，仍可能在后端出现偏向 O2 的优化决策。

原始诊断链接 argv 均未指定 `--lto-O`、`--lto-CGO`、`plugin-opt=O1/Os/Oz` 或自定义 LTO pipeline。相关证据：`raw/existing-evidence.json`、`raw/frontend-ir.json`、原项目的 `thinlto/*diagnostic*-command.json`、`execve.log`；对应源码哈希在 `raw/source-hashes.json`。LWE 主引擎确认移除了原有末尾 `-fno-lto`，第三方的 LTO 禁用设置未被混改，见原 `lwe/analysis/command-audit.json`。

## 2. `.text` 增大归因

| 主 ELF | Baseline `.text` | ThinLTO `.text` | 差值 | 其他同步变化 |
|---|---:|---:|---:|---|
| libphonenumber.so.7.0 | 107,924 B | 113,120 B | **+5,196 B** | `.dynsym` −4,976 B；`.dynstr` −33,847 B；`.ARM.exidx` −720 B |
| LWE common impl | 6,428,924 B | 6,465,192 B | **+36,268 B** | `.dynsym` −11,232 B；`.dynstr` −83,206 B；`.ARM.exidx` −31,072 B |
| LWE TV impl | 6,385,840 B | 6,424,256 B | **+38,416 B** | `.dynsym` −11,552 B；`.dynstr` −84,878 B；`.ARM.exidx` −30,544 B |

现有未剥离文件的 `.symtab` 对照显示：libphonenumber 有 122 个具名函数在 ThinLTO 侧不再单独出现，685 个同名函数仍存在；这些同名函数的正向 size 差累计 19,336 B。LWE common 对应为 5,672 个消失、25,919 个保留，正向差累计 482,200 B。符号大小累计**不能**直接求 `.text` 变化：别名、局部函数、padding、增删函数和节布局均会影响统计。其用途是定位代码增长的函数，而非计算净收益。

使用相同 bitcode/依赖对两个目标各做一次只读输入的**诊断重链**，仅增加 `--opt-remarks-filename` / `--opt-remarks-passes=inline`；不改变优化参数、RPM 或旧产物。新输出的 `.text` 分别仍为 113,120 B 与 6,465,192 B。LLVM 备注直接记录 libphonenumber **1,120** 次 `Passed/Inlined`，LWE common **34,610** 次。将 `Passed/Inlined` 的 caller/callee 与已有 ThinLTO summary 中的定义模块交叉核对，可保守确认跨模块内联至少 **172 / 24,034** 次。例如 libphonenumber 的 `LoadCompiledInMetadata` 与 `short_metadata_get` 分别来自 summary 模块 16/15；LWE `NetworkSharedResourceManager::initCookieSession` 与 `Mutex::lock` 分别来自 785/546。算法仅计入双方均有定义、模块集合不相交的记录，不把 summary 跨模块调用边误当作实际导入。

因此，**跨模块导入后内联确实发生，且与代码膨胀相关**。libphonenumber 两个增长最多的构造函数各记录 154/184 次后端内联，大小分别 3,288→6,424 B、3,976→5,708 B。LWE 最大的具名函数增长为 `CSSStyleDeclaration::setPropertyInternalFor<...>`，544→23,064 B；大量被消除的独立函数和缩小的 EHABI 表也与内联/函数消除相符。但当前证据不能将 `.text` 的每一个字节单独归因于跨模块内联；O2 后端其他变换、ARM 指令选择、分支布局和 GC 后节选择仍可能参与。详细逐符号数据、备注计数、原始备注归档及哈希在 `raw/function-diffs.json`、`raw/inline-remarks-summary.json` 和两个 `*.tar.zst` 中。

## 3. 弱动态导出与 ABI

libphonenumber 包的两个 DSO 合计丢失 **332** 个弱动态导出、增加 2 个；LWE common/TV 两套运行库按 ELF 路径计合计丢失 **1,802** 个弱导出、增加 4 个，含 profile 的重复组件。两个主要 LWE impl 分别丢失 695/715 个。没有观测到强导出消失；这不等于 ABI 安全。

机制有源码与实际解析记录支撑：LLD `ELF/InputFiles.cpp:1892–1893` 对可从符号表省略的 bitcode 定义设置 `ltoCanOmit`；`ELF/Symbols.cpp:365–379` 根据引用与可省略性决定 `isExported`；`ELF/LTO.cpp:238–268` 将可见性和动态导出要求交给 LLVM LTO；LLVM `lib/LTO/LTO.cpp:492–545,1253–1254` 可对未保留的符号做 internalization/dead-symbol 处理。对照旧 `*.resolution.txt`，libphonenumber 主 DSO 丢失的 315 个、LWE common/TV impl 丢失的 695/715 个弱符号，**全部**没有 `x`（`VisibleToRegularObj`）标记；`x` 不是独立的动态导出标记，故不能只凭它断言每个符号的最终优化路径，但这与未被当作外部保留符号一致。详细计数见 `raw/existing-evidence.json`。

多数名称属于 C++ 模板/COMDAT 弱定义，ThinLTO 将未纳入导出契约的此类定义内联、合并或消除属于预期机制；不过 `dlsym`、插件或另一个 DSO 仍可能观察到符号缺失。现有 loader smoke、libphonenumber 298/298 单测和静态硬化属性检查不能证明所有消费者安全，故原实验的严格 ABI **FAIL** 仍保留。若组件 owner 确定必须维持的弱导出，应先形成显式符号清单和消费者回归，再包级验证本版 LLD 的 version script / export list 等原生保留手段；这些手段可能改变符号抢占和版本语义，**本轮未验证、不得直接套用**。用全局 `--export-dynamic` 保留所有弱符号也会抵消轻量化目的，不作为平台策略。

## 4. 原生 size 配置与 Go/No-Go

本版已具备包级 `-flto=thin` 开关、前端 `-Os/-Oz`、`--lto-O0..3`、`--lto-CGO0..3`、`--thinlto-jobs` 与优化备注；源码中的 `--lto-O` **仅接受整数**，没有原生 `--lto-Os` / `--lto-Oz` 流水线。`-mllvm=-import-instr-limit=...` 是 `FunctionImport.cpp:81–83` 的 hidden 内部调参；定制 `--lto-newpm-passes` 也会提高维护与回归成本。它们均不适合在当前证据下作为成熟的平台轻量化默认配置。前端 `-Oz` 会改变原始包编译等级，并非本次现有 ThinLTO 单变量的自然修复；`--lto-O1` 是降低优化等级，不保证减少 ELF/RPM，也可能损害运行性能，不能凭猜测推广。

**本阶段 No-Go：不再执行新的定向优化 A/B。** 原因是 nsjail 净收益只有 96 B RPM；libphonenumber 虽缩小 3,612 B RPM，但弱导出 ABI 未获准；LWE common/TV 运行 RPM 分别**增大 23,976 / 24,768 B**，且有历史 LTO/GC 风险和同样的 ABI 问题。更改 import 阈值、内联阈值或 LTO O 级别没有已证实的高价值收益路径，做参数扫描会掩盖上述门禁。先由包 owner 明确弱导出契约及 LWE GC/业务测试入口；仅当这些门禁可验证并且有清晰的包级 size 目标时，再评估一个预注册的原生参数单变量实验。平台仍维持默认关闭、按包开启；回退方式是不定义原有 `thinlto_experiment` 宏并重建该包。

| 判定项 | 结果 |
|---|---|
| 包级 ThinLTO 构建与 backend | PASS（原三包证据；本轮核对等级） |
| 原 `-Os/-O2` 传递关系 | PASS（前端和后端已分层确认） |
| 代码膨胀归因 | PASS（跨模块内联已证实；逐字节分解 UNKNOWN） |
| 严格弱导出 ABI | FAIL（原 A/B 不变） |
| 新轻量化参数实验 | NOT_RUN（无高价值、可控单变量） |
| 平台默认启用 | NO-GO |

## 复核与交付

原实验 A/B 数据以 `../thinlto_platform/REPORT.md` 和各包 `analysis/raw.json` 为准。本轮脚本仅读取这些既有文件：`python3 experiments/thinlto_size_strategy/analyze_existing.py`、`function_diffs.py`、`summarize_remarks.py`。重跑前需要原有完整本地 bitcode、未剥离 ELF 与 `.index.dot`；GitHub 精选交付不包含这些大型原始输入。诊断重链命令、退出状态、原始优化备注在 `raw/*inline-diagnostic.tar.zst` 中；该归档不含 backend cache 和大 ELF，但包含完整备注、命令及日志。诊断链接产物的哈希记录在归档内 `result.json`，本地未发布的大 ELF 保留在独立实验目录。所有新增交付文件由 `SHA256SUMS` 校验。报告中的跨模块计数仅对已记录备注和 summary 的保守交集有效；未开展真实设备性能或内存测试。
