# Tizen LLVM/LLD 轻量化研究周报（2026-12-07 ～ 12-11）

2026-12-11

本周共跟踪 26 项 LLVM/LLD 轻量化方案：3 项完成真机验证，4 项完成包级或原型验证，1 项完成组件验证，11 项完成普查，7 项已排除或暂停。验证平台为 Tizen headed RPi4（ARMv7l）。TV 镜像尚未完成 LLD 适配，所有结论都还不是 TV 产品验收结果。

> 图表使用 Mermaid 绘制，在 GitHub、GitLab 或装有 Mermaid 插件的编辑器中可以直接显示；每张图下方都附有数据表。

## 优化方案说明（改了什么）

下面逐项说明每个有效方案解决的问题、具体改动（补丁、编译或链接选项）和改动位置；各方案的效果数据见下一节"有效优化方案总览"。补丁都保存在研究仓库中，研究阶段暂不提交正式评审。

### 1. Guarded RELR（LLD 下游补丁）

- **问题：** ARM32 共享库里有大量相对重定位（`R_ARM_RELATIVE`），每条在 `.rel.dyn` 中占 8 字节。RELR 格式可以把它们压缩成位图，但只有支持 `DT_RELR` 的 glibc（2.36 及以上）加载器才认识；直接全局加 `-z pack-relative-relocs` 有兼容风险。
- **改动：** 在 LLD 中加一个"守卫"：链接 ARM32 共享库时，只有确认链接输入中的 `libc.so.6` 定义了 `GLIBC_ABI_DT_RELR` 版本（即运行时加载器支持 RELR），才自动启用 RELR 压缩，否则保持原样；可执行文件暂不启用。软件包的构建脚本和编译选项都不用改。
- **补丁：** LLD 下游提交 `3bf2e511`，已移植到 tizen_base（HEAD `d690b3a`），`check-lld` 2,557 项 0 失败。

### 2. Safe ICF（LLD 默认启用 `--icf=safe`）

- **问题：** 不同函数编译出的机器码完全相同（模板实例化、简单包装函数等），链接后各占一份。
- **改动：** Tizen LLD 下游补丁在 `lld/ELF/Driver.cpp` 中，满足条件时默认启用 `--icf=safe`。Safe 模式只合并地址没有被取用的函数（依据编译器生成的地址重要性表 `.llvm_addrsig`），不改变函数指针比较的语义。
- **补丁：** LLD 下游提交 `96bcbbe6`（`Driver.cpp` 11 行）。原版 ICF 在 ARM32 上有异常处理误合并缺陷，必须和下面第 3 项的修复一起使用。

### 3. EHABI 感知 ICF v2（自研 LLD 补丁）

- **要解决的问题：** ARM32 的异常展开信息不在函数代码里，而是放在单独的 `.ARM.exidx` / `.ARM.extab` 节中。上游 LLD 的 ICF 只比较函数代码及其直接重定位，不比较这些展开信息。于是两个函数代码完全相同、但 catch 子句或清理动作不同时，也会被合并成一份；合并后只剩其中一份的展开表，异常从另一个函数抛出时就会走错处理逻辑。Dali3 中有 77 处这样的错误合并，最小 C++ 程序在 QEMU 中复现出了错误的 catch 结果；LLVM 最新主线同样存在这个缺陷。
- **第一步：正确性修复**（`arm-ehabi-icf-correctness.patch`）：函数只要引用了 `.ARM.extab`（带 personality 和 LSDA 的展开信息）就一律不合并，只合并展开信息为 CANTUNWIND 或内联描述且完全相同的函数。结果正确，但过于保守：Dali3 只保留了 60.5% 的 ICF 收益。
- **v2**（`ehabi-icf-v2.patch`）：对引用 `.ARM.extab` 的函数，进一步逐字节比较 extab 内容，以及其中每个重定位的偏移、类型、目标符号和加数；完全相同才允许合并，无法判断的编码仍然拒绝合并。
- **改动位置：** 只改 `lld/ELF/ICF.cpp` 和 ARM lit 测试。

### 4. 共享运行库 helper（自研 Clang 选项 `-fshared-libgcc-helpers`）

- **问题：** ARM32 对除法等部分运算没有对应指令，编译器会调用 `__aeabi_*` 运行库 helper。现在每个共享库都从静态 `libgcc.a` 复制一份 helper 代码，全镜像 594 个 ELF 合计重复约 735 KB。
- **改动：** 动态链接时让这些 helper 优先绑定到共享的 `libgcc_s.so.1`，不再复制到每个库中。产品形态是新的 Clang 驱动选项 `-fshared-libgcc-helpers`（默认关闭）：在 ARM 动态链接中，于驱动生成的第一个 `-lgcc` 之前插入 `--push-state --as-needed -lgcc_s --pop-state`。研究阶段的 GStreamer 包级验证，是在 LDFLAGS 中加一个 `-L` 指向私有链接脚本 `INPUT(AS_NEEDED(/lib/libgcc_s.so.1) <libgcc.a>)`，效果相同。
- **补丁：** `clang-shared-libgcc-helpers.patch`，只改驱动选项表、`CommonArgs.cpp` 中的 `AddLibgcc` 和一个 lit 测试。

### 5. ARM 硬件除法（编译选项 `-mhwdiv=thumb`）

- **问题：** Tizen ARM 构建使用 `-march=armv7-a`，默认不假定 CPU 有除法指令，所有 32 位除法都调用软件 helper，每次约 60 ns。
- **改动：** 编译选项追加 `-mhwdiv=thumb`，让 Thumb-2 代码直接使用 `sdiv` / `udiv` 指令；其他参数（`-march=armv7-a -mtune=cortex-a8 -mfpu=neon -mfloat-abi=softfp`）和浮点 ABI 不变。在 GStreamer Core 中，39 处 32 位除法 helper 调用变成了 34 条 `sdiv` 和 5 条 `udiv`；64 位除法没有对应指令，仍走 helper。
- **前提：** 全部产品 CPU 都支持硬件除法（`idivt`）；RPi4 支持。

### 6. unwind 表缩减（C 代码 `-fno-exceptions`）

- **问题：** Tizen ARM 的 `%__optflags` 对 C 代码也加了 `-fexceptions`，纯 C 函数也会生成 `.ARM.exidx` / `.ARM.extab` 展开信息；全镜像 exidx + extab 共 22.9 MB。
- **改动：** 在 GStreamer 的 spec 中给 C 代码的 CFLAGS 追加 `-fno-exceptions`，C++ 代码不变。
- **代价：** C 函数不再有展开信息，设备端 `backtrace()` 从 7 帧降到 1 帧；如果有 C++ 异常穿过 C 函数，或依赖 `pthread_cancel` 的清理处理，也会受影响。需要产品确认后才能采用。

### 7. Kernel 适配 LLD（删除一行链接器覆盖）

- **问题：** 内核已经用 LLVM 工具链构建，但 kdbus 模块的 Makefile 写死了 `LD = ${CROSS_COMPILE}ld`，导致 `kdbus.o` 的中间链接仍由 GNU BFD 完成，内核链接没有完全切换到 LLD。
- **改动：** 在 `platform/kernel/linux-tizen-modules-source` 的 `kernel/Makefile` 中删除这一行，改由 Kbuild 统一提供链接器（LLVM 构建用 `ld.lld`，GCC 构建仍用 BFD）。
- **提交：** `1c26a478`，已进入新 QB `20261125.130358`；GCC/BFD 构建的产物逐字节不变。

## 有效优化方案总览

目前共有 7 项方案取得实测效果：6 项改善体积，1 项改善性能（ARM 硬件除法）。整镜像层面，Guarded RELR 和 Safe ICF 分别让镜像 ELF 减少 6.78 MB 和 5.57 MB。运行时内存本周完成了真机归因（见"运行时内存"一节），还没有方案测出内存下降。

| 方案 | 类别 | 关键数据 | 验证程度 |
| --- | --- | --- | --- |
| Guarded RELR | 体积 | 整镜像 ELF −6.78 MB（−1.07%），1,329 个 ELF 启用；动态重定位表 −6.92 MB | 整镜像配对（E3） |
| Safe ICF | 体积 | 整镜像 ELF −5.57 MB（−0.88%），其中 `.text` −2.61 MB | 整镜像配对（E3） |
| EHABI 感知 ICF v2（自研） | 体积、正确性 | Dali3 保留 98.95% 的 ICF 收益（只修正确性的版本为 60.5%）；修复 ARM 异常处理误合并缺陷 | 包级 + QEMU（E4） |
| 共享运行库 helper（含自研 Clang 选项） | 体积 | GStreamer 157 个 ELF 的 `.text` −137,584 B（−1.67%）；全镜像上限 735 KB；真机上无可测的性能损失 | 包级 + 真机（E4 + E5） |
| ARM 硬件除法 | 性能 | 32 位除法耗时 6.3 ns，软件 helper 为 59–61 ns，降到约 10% | 真机（E5） |
| unwind 表缩减 | 体积 | GStreamer ELF −206,180 B（−1.49%），13 个运行时 RPM −90,648 B；代价是栈回溯从 7 帧变为 1 帧 | 包级（E3 + E4） |
| Kernel 适配 LLD | 体积、工具链 | 内核与 59/59 个模块由 LLD 链接；kdbus 中间对象 −20.22%，最终模块 −0.79% | 真机启动（E5） |

### 整镜像：RELR 和 Safe ICF 分别让 ELF 减少 6.78 MB 和 5.57 MB

```mermaid
xychart-beta horizontal
    title "整镜像 ELF 减少量（MB）"
    x-axis ["Guarded RELR", "Safe ICF"]
    y-axis "MB" 0 --> 8
    bar [6.78, 5.57]
```

| 方案 | 镜像 ELF 减少 | 占基线 ELF 合计 | 说明 |
| --- | ---: | ---: | --- |
| Guarded RELR | 6,783,840 B | −1.07% | 1,329 个 ELF 启用 RELR |
| Safe ICF | 5,569,788 B | −0.88% | 其中 `.text` 减少 2.61 MB |

来源：同源配对的 Baseline、RELR、ICF 三张 RPi4 镜像（Baseline 1247737），rootfs 中 2,838 个 ELF 逐文件对比；基线 ELF 合计 636.33 MB。两项分别在独立镜像中测得，不相加；数字为未压缩的 ELF 体积。

### 代表组件上，各方案让体积减少 0.79% 到 4.2%

```mermaid
xychart-beta horizontal
    title "代表组件上的体积减少（%）"
    x-axis ["Safe ICF + 修复（Dali3 .text）", "共享 helper（GStreamer .text）", "unwind 表缩减（GStreamer ELF）", "Kernel 适配 LLD（kdbus.ko）"]
    y-axis "%" 0 --> 5
    bar [4.2, 1.67, 1.49, 0.79]
```

| 方案 | 组件与指标 | 减少 |
| --- | --- | ---: |
| Safe ICF + 修复 | Dali3 的 `.text`，对比不开 ICF | 4.2% |
| 共享运行库 helper | GStreamer 157 个 ELF 的 `.text` | 1.67% |
| unwind 表缩减 | GStreamer 157 个 ELF 合计 | 1.49% |
| Kernel 适配 LLD | kdbus.ko 最终模块 | 0.79% |

来源：Dali3 精确复现重链；GStreamer 1.24.11 单变量 GBS 包级 A/B；Kernel LLD 结项报告（固定输入 A/B）。数字相对各自的 Baseline；组件和指标不同，不能相加。

性能方面，ARM 硬件除法让 32 位除法耗时降到软件 helper 的约 10%，详见下文"重点成果数据"中的除法图。

## 本周工作进展

1. **新方案"运行库 helper 共享调用"完成包级和真机验证。** GStreamer 157 个 ELF 的 `.text` 减少 1.67%（−137,584 B），依赖库的集合和顺序都不变。RPi4 上每次除法的耗时差异只有 0.4–0.7%，管线耗时无法区分。产品化形态的 Clang 驱动选项原型已完成。
2. **ICF：定位并修复了上游 LLD 的一个 ARM 正确性缺陷。** 在 Dali3 中，原版 ICF 把 77 处异常处理不同的函数合并成了一份；用最小 C++ 程序在 QEMU 中复现出了错误的 catch 结果。自研的 EHABI 感知 ICF v2 在保证正确的前提下，保留了 Dali3 98.95% 的 ICF 收益，修复版只有 60.5%。该缺陷在 LLVM 最新主线（2026-12-10）上同样可以复现；两套修复已移植到主线，`check-lld` 2,648 项 0 失败，上游复现材料已准备好。
3. **ARM 硬件除法：** RPi4 上 32 位除法的耗时只有软件 helper 的约 10%。全镜像 32 位除法 helper 的静态上限是 409,816 B。
4. **Kernel 适配 LLD 完成工程结项。** 删除 kdbus 模块 Makefile 中一行链接器覆盖后，RPi4 内核、ARM 解压器和 59 个模块的链接全部由 LLD 完成。kdbus 中间对象减少 20.22%（−506,628 B，几乎全部来自 `.debug_str` 去重），最终模块减少 0.79%。三组 GCC/BFD 构建对照逐字节一致；新 QB 内核在真机上正常启动，59/59 个模块 SHA 一致。链接耗时和峰值内存的上升已定位到共享 libLLVM 的加载和调试字符串合并；5 类改进原型都没有无代价的替代方案，保持默认配置。
5. **unwind 表缩减完成包级验证。** C 代码改用 `-fno-exceptions` 后，GStreamer ELF 减少 206,180 B（−1.49%），13 个运行时 RPM 减少 90,648 B（−1.59%）。代价是设备端栈回溯从 7 帧变为 1 帧，需要产品确认后才能采用。
6. **动态符号表瘦身进入 gRPC 包级验证。** 在与镜像相同的 Toolchain 快照上构建出的 Baseline，与镜像中 23 个 gRPC 库逐字节一致（Clang/LLD 22.1.8），保证了对比的可信度。白名单 5,808 个符号，静态估算可减少 929 KB；Candidate 包级验证进行中。
7. **整镜像验证：** Guarded RELR 使镜像 ELF 减少 6.78 MB（1,329 个 ELF 启用，重定位节 −6,918,456 B）；Safe ICF 使镜像 ELF 减少 5.57 MB（`.text` −2.61 MB）。两项均为同源配对镜像实测。
8. **全镜像普查（2,837 个 ELF，共 636 MB）量化了新方向的规模：** 动态符号表 64.1 MB，unwind 表 22.9 MB，TFLite 两个库有 438 KB 逐字节相同的函数体。
9. **运行时内存完成同镜像真机分析。** Private Dirty 最大的 30 个 ELF 实测共 17.5 MB，主要是小型基础库在每个进程中各自做重定位产生的固定开销；其中约 15 MB 在由 systemd 直接启动的服务中，无法跨进程共享。
10. **评估了 Chromium/WebEngine 内存方向。** 链接器能影响的部分主要是 `libchromium-impl.so` 每个进程约 5.8 MB 的重定位脏页。主要杠杆是相对布局的 vtable 和进程启动方式，不需要替换 Chromium 自带的工具链。已形成三步研究方案：摸清构建参数和脏页来源 → 用我们的 LLD 重链 → 真机多进程测量。
11. **ThinLTO、Machine Outliner、Global Function Merging 已排除，不作为体积手段。** 各项都有包级或对象级数据支撑。

## 优化方案全景

| 进度 | 数量 | 方案 |
| --- | ---: | --- |
| 真机验证 | 3 | 共享 helper、ARM 硬件除法、Kernel 适配 LLD |
| 包级/原型验证 | 4 | Guarded RELR、ICF v2（自研）、Clang 驱动选项（自研）、unwind 表缩减 |
| 组件验证 | 1 | Safe ICF + 修复 |
| 普查/机制 | 11 | 动态符号表瘦身、跨库重复代码、可写页/RELRO 共享、Chromium 重定位脏页、ARM 代码改 Thumb-2、残留节清理、DSO 依赖精简、运行库替换、WPD、Kernel DCE、Kernel CodeGen |
| 已排除/暂停 | 7 | ThinLTO、Machine Outliner、Function Merging、Bsymbolic/可见性、Kernel ThinLTO、Balanced Partitioning、LLD 链接开销优化 |

8 项方案已完成组件级及以上验证；普查阶段的 11 项均已有全镜像规模数据，下一步按收益和风险挑选进入组件验证。

## 全部优化方案进度明细

共 26 项，按进度排列；证据等级（E1–E5）的定义见文末。关键数据均为静态字节或指定场景的测量值，不同口径的数字不能相加。

| 方案 | 方向 | 进度 | 关键数据 | 证据 | 下一步 |
| --- | --- | --- | --- | --- | --- |
| 运行库 helper 共享调用（新） | 体积 | 真机验证 | GStreamer 157 个 ELF：`.text` −137,584 B（−1.67%），ELF −121,816 B，13 个运行时 RPM −16,788 B；依赖库集合与顺序不变；RPi4 上每次除法耗时差 0.4–0.7%，管线耗时无法区分；每进程 Private Dirty +12 KiB；全镜像静态上限 735,400 B（594 个 ELF） | E4 + E5 | 以 Clang 驱动选项为产品形态，评估第二个组件 |
| ARM 硬件除法 | 体积、性能 | 真机验证 | GStreamer Core `.text` −744 B；全镜像 32 位除法 helper 上限 409,816 B；RPi4 上 32 位除法耗时约为软件 helper 的 10% | E2 + E5 | 确认全部产品 CPU 支持 `idivt` |
| Kernel 适配 LLD（kdbus 模块链接修复） | 体积、工具链 | 真机验证 | 内核、ARM 解压器和 59 个模块全部由 LLD 链接；kdbus.o −506,628 B（−20.22%），其中 `.debug_str` −506,147 B；最终 kdbus.ko −1,292 B（−0.79%），少 81 个冗余 ARM 映射符号；三组 GCC/BFD 构建对照逐字节一致；新 QB 真机启动正常，59/59 个模块 SHA 一致；代价：kdbus.o 链接 5.6 → 11.9 ms，峰值 RSS 7,700 → 53,348 KiB | E4 + E5（启动） | 已工程结项；Kernel owner 审批，设备端 kdbus 功能测试 |
| Guarded RELR | 体积 | 包级/原型验证 | 1,329 个 ELF 启用；重定位节 −6,918,456 B，配对 ELF −6,783,840 B；LLD 回归 2,557 项 0 失败 | E3 | 同镜像真机内存复测 |
| EHABI 感知 ICF v2（自研） | 体积、正确性 | 包级/原型验证 | Dali3 ICF 收益保留率 98.95%（修复版 60.5%）；3,167/3,167 处折叠审计一致；`check-lld` 2,560 项 0 失败；5 类负例均不误合并；QEMU 异常处理测试正确；LLVM 主线上同样复现原缺陷，补丁移植到主线后回归 2,648 项 0 失败 | E4 | 组件包构建；真机 C++ 异常路径测试 |
| Clang 驱动选项 `-fshared-libgcc-helpers`（自研） | 工具链 | 包级/原型验证 | 默认关闭；5/5 个目标的重链结果与研究方案逐字节一致；Clang 驱动测试无新增失败；用户自己写了 `-lgcc` 时也能正确生效 | E3 | 完整工具链环境回归 |
| unwind 表缩减（C 代码 `-fno-exceptions`） | 体积 | 包级/原型验证 | 全镜像 exidx + extab 22.9 MB；GStreamer 包级：ELF −206,180 B（−1.49%），13 个运行时 RPM −90,648 B（−1.59%）；代价：栈回溯从 7 帧降到 1 帧 | E3 + E4 | 产品 owner 决定设备端回溯是否必需 |
| Safe ICF + EHABI 正确性修复 | 体积、正确性 | 组件验证 | 相对 `--icf=none`：GStreamer ELF −17,264 B，Dali3 ELF −171,056 B（`.text` −4.2%）；LLD 回归 2,559 项 0 失败；2,555/2,555 处折叠审计一致 | E2 | 由 v2 承接 |
| 动态符号表瘦身 | 体积 | 普查/机制 | `.dynsym` + `.dynstr` 64.1 MB，其中无直接使用者的导出约 48.6 MB；3 个 gRPC 库外泄约 5,900 个内嵌 absl 导出（约 1.43 MB） | E1 | gRPC version script 包级 A/B |
| 跨库重复代码 | 体积 | 普查/机制 | TFLite 两库逐字节相同的函数体 438,088 B，另有最多 2.02 MB 仅地址不同；OpenBLAS 两个变体约 8.9 MB（按同名符号估算） | E1 + E2 | TFLite owner 确认内嵌版本 |
| 减少每库可写页 / 跨进程共享重定位页 | 运行时内存 | 普查/机制 | 同镜像 Private Dirty 前 30 个 ELF：实测 17.5 MB，重定位估算 18.6 MB；其中 27 个小型基础库实测 13.9 MB；systemd 启动的服务占 15.0 MB 且全部私有；链接布局最多只能节省 29 个虚拟页 | E5（测量） | 可行性评估 |
| Chromium 重定位脏页 | 运行时内存 | 普查/机制 | `libchromium-impl.so` 被重定位写到 1,452 页（5,808 KiB），与实测 Private Dirty 相同 | E1 + E3 | Chromium owner 评估构建选项 |
| ARM 模式代码改 Thumb-2 | 体积 | 普查/机制 | 导出函数中 ARM 模式约 41.4 MB（估算值），手写汇编与编译生成尚未区分 | E1 | 获取 OpenBLAS 构建参数 |
| 残留非 ALLOC 节清理 | 体积 | 普查/机制 | 非 ALLOC 节 5.44 MB，节头表 3.22 MB，主要在 tizen-debug 包中 | E1 | 低优先级 |
| DSO 依赖精简 | 体积、启动 | 普查/机制 | GStreamer、GLib 的使用者分布广；`DT_NEEDED` 不能代表动态加载 | E1 | 组件 owner 评估 |
| 运行库替换（compiler-rt / libunwind） | 体积 | 普查/机制 | 2,352/2,838 个 ELF 直接依赖 `libgcc_s` | E1 | 先推进共享 helper |
| Whole Program Devirtualization | 体积、性能 | 普查/机制 | Dali3 bitcode 中没有类型元数据，构建未开启 whole-program-vtables | E1 | 需先证明 ABI 封闭 |
| Kernel DCE | 内核体积 | 普查/机制 | 官方 RPi4 内核配置支持但未开启；构建方案已就绪 | E1 | 同源构建对比 |
| Kernel CodeGen 优化 | 内核 | 普查/机制 | 当前为 `CONFIG_CC_OPTIMIZE_FOR_PERFORMANCE` | E1 | 热点 profile 后做单变量 A/B |
| ThinLTO | 体积 | 已排除/暂停 | 真实效果 `.text` +30,548 B（+0.37%）；表面上的缩减来自 helper 绑定方式变化，并由此引出共享 helper 方案 | E2 | 不作为体积手段 |
| Machine Outliner | 体积 | 已排除/暂停 | GStreamer ELF −2.07%，但主 RPM +2.24%，13 个运行时 RPM +125,692 B | E2 | 不推进 |
| Global Function Merging | 体积 | 已排除/暂停 | Dali3 真实对象分配节 +10,760 B | E1 | 不推进 |
| `-Bsymbolic-functions` / 符号可见性 | 体积、运行时 | 已排除/暂停 | GStreamer 已默认开启；补加后只有 CUDA 库变化（−5,592 B）；全镜像只有 150 页脏页可由此类选项消除 | E3 | 暂停 |
| Kernel ThinLTO | 内核 | 已排除/暂停 | 该 ARM32 内核配置不支持 Clang LTO | E1 | 需先建立 ARM32 LTO 支持 |
| Balanced Partitioning | 体积 | 已排除/暂停 | 历史 LWE 数据：RPM −3.77%，但链接时间 +122.5%，峰值内存 +15.4% | E2 | 暂停 |
| LLD 链接开销优化（Kernel 场景） | 构建性能 | 已排除/暂停 | 根因：共享 libLLVM 的加载与驻留（约占 RSS 差额 79%）、`.debug_str` 合并、并行策略；静态链接、专用 DSO、RELR、调整线程数、调试字符串偏移查询 5 类原型都有得有失（如静态链接快 22% 但峰值内存 +15%、安装体积 +37%） | E2 | 已结项，保持默认配置；LLVM 自身 PGO/ThinLTO/BOLT 另立方向 |

## 重点成果数据

### ICF：正确性与收益兼得

**要解决的问题：** ICF（Identical Code Folding）把机器码相同的函数合并成一份来缩小代码。在 ARM32 上，异常展开信息存放在代码之外的 `.ARM.exidx` / `.ARM.extab` 中，而上游 LLD 合并时不比较这部分，会把"代码相同、异常处理不同"的函数错误地合并，导致异常被错误的 catch 处理。只修正确性的版本通过"不合并任何带 extab 的函数"避开了错误，但损失了约 40% 的收益；v2 比较 extab 内容和重定位，异常处理完全相同的函数仍可合并。具体改动见"优化方案说明"第 3 项。

```mermaid
xychart-beta horizontal
    title "Dali3 ICF 收益保留率（%，原版 LLD = 100%）"
    x-axis ["修复版", "v2（自研）"]
    y-axis "%" 0 --> 100
    bar [60.5, 98.95]
```

| 组件 | 版本 | `.text` 节省 | 原版节省 | 保留率 |
| --- | --- | ---: | ---: | ---: |
| Dali3 3.0.0 | 修复版 | 72,820 B | 120,364 B | 60.5% |
| Dali3 3.0.0 | v2（自研） | 119,104 B | 120,364 B | 98.95% |
| GStreamer 1.24.11 | 修复版 | 14,892 B | 15,180 B | 98.1% |
| GStreamer 1.24.11 | v2（自研） | 14,892 B | 15,180 B | 98.1% |

来源：169 个链接产物精确复现后重链，相对 `--icf=none` 的 `.text` 字节变化（原版含错误合并）。修复版为了正确性放弃了 Dali3 约 40% 的 ICF 收益；v2 只拒绝异常处理确实不同的合并，收益几乎全部收回，且 3,167 处合并全部通过审计。

### 除法：硬件指令的性能收益

```mermaid
xychart-beta
    title "RPi4 32 位无符号除法耗时（ns）"
    x-axis ["静态 helper（现状）", "共享 helper", "硬件除法"]
    y-axis "ns" 0 --> 70
    bar [59.35, 59.70, 6.32]
```

| 运算 | 静态 helper（现状） | 共享 helper | 硬件除法 |
| --- | ---: | ---: | ---: |
| 32 位无符号除法 | 59.35 ns | 59.70 ns | 6.32 ns |
| 32 位有符号除法 | 61.41 ns | 61.66 ns | 6.31 ns |
| 64 位无符号除法 | 302.80 ns | 304.76 ns | 305.71 ns |

来源：RPi4 真机微基准，Tizen Clang/LLD 22.1.8，每组 10 次交替测量的中位数。64 位除法没有对应的硬件指令，三种方式都调用 helper。共享 helper 的调用开销可以忽略；硬件除法的瓶颈在于产品 CPU 是否都支持 `idivt`。

### GStreamer 包级对比

| 方法 | 13 个运行时 RPM 压缩后字节变化 | 说明 |
| --- | ---: | --- |
| 运行库 helper 共享调用 | −16,788 B | 性能无明显代价，已完成真机验证 |
| C 代码 `-fno-exceptions` | −90,648 B | 代价：栈回溯从 7 帧降到 1 帧 |
| Machine Outliner | +125,692 B | ELF 变小，但压缩后的 RPM 变大 |

来源：GStreamer 1.24.11 单变量 GBS 包级 A/B。三项都在同一 GStreamer 源码和依赖下只改一个变量构建。`-fno-exceptions` 节省最多，但以失去设备端栈回溯为代价，需要产品决定。

### Kernel 适配 LLD：体积收益与链接代价

```mermaid
xychart-beta
    title "kdbus：BFD 与 LLD 的字节数对比（KB）"
    x-axis ["kdbus.o", ".debug_str", "kdbus.ko"]
    y-axis "KB" 0 --> 2600
    bar [2505.2, 602.0, 162.6]
    bar [1998.6, 95.8, 161.3]
```

| 指标 | BFD | LLD | 变化 |
| --- | ---: | ---: | ---: |
| kdbus.o 中间对象 | 2,505,192 B | 1,998,564 B | −20.22% |
| 其中 `.debug_str` | 601,961 B | 95,814 B | −84.08% |
| kdbus.ko 最终模块（已剥离） | 162,584 B | 161,292 B | −0.79% |
| 链接耗时中位数 | 5.647 ms | 11.878 ms | +110.33% |
| 链接进程峰值 RSS | 7,700 KiB | 53,348 KiB | +592.83% |

来源：Kernel LLD 专项结项报告（LLD-Image-Verify kernel-result，提交 9ba50d3），RPi4 ARMv7l 内核 6.12.80 固定输入 A/B；图中第一组柱为 BFD，第二组为 LLD。LLD 会合并 BFD 没有去重的调试字符串，所以中间对象明显变小。进入最终模块时调试信息被剥离，收益只剩 0.79%（−1,292 B），主要是符号表少了 81 个冗余的 ARM 数据映射符号；`.text`、`.rodata`、`.data`、`.bss` 大小不变。代价是这类小规模链接变慢、占用更多内存。根因已定位到共享 libLLVM 的加载与驻留（约占 RSS 差额的 79%）和调试字符串合并；5 类改进原型都没有找到同时改善耗时、内存和安装体积的方案，因此保持默认配置。

## 全镜像普查

```mermaid
xychart-beta horizontal
    title "Baseline rootfs ELF 主要组成（MB）"
    x-axis [".text 代码节", ".dynsym + .dynstr", ".ARM.exidx + .ARM.extab", "非 ALLOC 节", "节头表"]
    y-axis "MB" 0 --> 400
    bar [370.5, 64.1, 22.9, 5.4, 3.2]
```

| 组成 | 大小 | 占全部 ELF | 对应方向 |
| --- | ---: | ---: | --- |
| `.text` 代码节 | 370.5 MB | 58.2% | 共享 helper、ICF、硬件除法、跨库重复 |
| `.dynsym` + `.dynstr` 动态符号表 | 64.1 MB | 10.1% | 符号表瘦身：48.6 MB 无直接使用者 |
| `.ARM.exidx` + `.ARM.extab` | 22.9 MB | 3.6% | unwind 表缩减（与栈回溯取舍） |
| 非 ALLOC 节 | 5.4 MB | 0.9% | 主要在 tizen-debug 包 |
| 节头表 | 3.2 MB | 0.5% | 低优先级 |

来源：RPi4 Baseline rootfs 全部 ELF 的节普查（2,837/2,837 个文件 SHA 核验，共 636.3 MB）。普查把新方向的规模落到了具体的节和库：符号表和 unwind 表合计约 87 MB，是 `.text` 之外的主要体积来源。此外，TFLite 两个库经逐字节比较有 438 KB 函数体完全相同；导出函数中约 41.4 MB 是 ARM 模式（估算值）。

## 运行时内存

本周开始从静态体积扩展到运行时内存，重点是每个进程无法共享的 Private Dirty。

```mermaid
pie showData
    title RPi4 Idle PSS 构成（KiB，51 个常驻进程）
    "匿名内存（heap、栈、JIT）" : 119276
    "ELF 映射：其余 PSS" : 86934
    "ELF 映射：Private Dirty" : 44276
    "其他文件、设备、GPU" : 18643
    "取整与采样残差" : 1355
```

来源：RPi4 Idle smaps 快照（51 个稳定进程，3 轮取中位轮），PSS 合计 270,484 KiB；ELF 映射的 Private Dirty 占 16.4%。

**重定位估算与实测 Private Dirty 逐库吻合**（Private Dirty 前 10 个 ELF；前 30 个合计实测 17,508 KiB，估算 18,640 KiB）：

| 库 | 实测 Private Dirty | 重定位估算 | 重定位页数 × 进程数 |
| --- | ---: | ---: | ---: |
| libcrypto.so.3 | 2,088 KiB | 2,784 KiB | 58 × 12 |
| libstdc++.so.6.0.33 | 1,124 KiB | 1,032 KiB | 6 × 43 |
| libgallium-24.3.4.so | 1,088 KiB | 1,072 KiB | 67 × 4 |
| libxml2.so.16.1.1 | 932 KiB | 888 KiB | 6 × 37 |
| libgio-2.0.so.0.8000.5 | 848 KiB | 936 KiB | 6 × 39 |
| libblkid.so.1.1.0 | 784 KiB | 860 KiB | 5 × 43 |
| libcynara-commons.so.0.27.0 | 596 KiB | 656 KiB | 4 × 41 |
| libsystemd.so.0.27.1 | 592 KiB | 640 KiB | 4 × 40 |
| libc.so.6 | 580 KiB | 612 KiB | 3 × 51 |
| ld-linux.so.3 | 580 KiB | 612 KiB | 3 × 51 |

来源：RPi4 同一镜像 3 轮 Idle 快照；30/30 个 ELF 从设备只读复制并核验 SHA 后解析。估算 = 加载时必然被重定位写到的页数 × 加载该库的进程数 × 4 KiB。

- **结论：** ELF 的私有脏页主要来自每个进程各自做一次重定位。前 30 个库中有 27 个是小型基础库，每个只有 2–6 个页被重定位写到，但被 20–50 个进程分别加载。
- **含义：** 一页里只要还有一个重定位就会被写脏，单纯减少重定位数量释放不了多少页。按进程来源拆分：由 systemd 直接启动的服务占约 15.0 MB，全部私有；由 launchpad 预启动后 fork 的应用只占 3.0 MB，另有 1.7 MB 已经共享。调整链接布局最多只能节省 29 个虚拟页。因此主要手段是让常驻服务也从预先初始化好的进程 fork，共享重定位后的页；这属于系统启动方式，需要系统 owner 评估。
- **Chromium：** 在运行 Chromium 的镜像上，`libchromium-impl.so` 被重定位写到的 1,452 页（5,808 KiB）与实测 Private Dirty 完全相同。Chromium 使用自带的 LLD，需要在 Chromium 的构建中处理。
- **共享 helper 的运行时代价：** 代码段缩小，但每个进程多写几个 GOT 项；GStreamer 单进程测得 Private Dirty +12 KiB。

## 自研的 LLVM/LLD 改动与工具

本周形成 4 项自研的工具链改动，均保存在研究仓库中，研究阶段暂不提交正式评审。

| 改动 | 作用 | 验证情况 |
| --- | --- | --- |
| LLD ARM EHABI ICF 正确性修复 | 不再把异常处理不同的 ARM 函数合并成一份 | LLD 回归 2,559 项 0 失败；实际组件 2,555/2,555 处折叠审计一致 |
| LLD EHABI 感知 ICF v2 | 异常展开信息完全相同的函数仍可合并，收回修复带来的体积损失 | `check-lld` 2,560 项 0 失败；3,167 处折叠审计一致；5 类负例；QEMU 异常处理测试 |
| Clang 驱动选项 `-fshared-libgcc-helpers` | 动态链接时让运行库 helper 优先绑定共享的 `libgcc_s`，代码不再复制到每个库中 | 5/5 个目标的重链结果逐字节一致；驱动测试无新增失败 |
| Guarded RELR | 在保证兼容的前提下启用 RELR 压缩相对重定位 | LLD 回归 2,557 项 0 失败；镜像级配对比较 |

配套的验证工具包括：精确复现重链（先复现原始产物的 SHA，再改单一变量）、EHABI 输入级折叠审计、全镜像 ELF 普查、重定位脏页分析。

## 下周计划

1. 共享 helper：完善 Clang 驱动选项并做完整工具链回归；选第二个组件评估推广。
2. EHABI 感知 ICF v2：组件包构建，并在真机上测试 C++ 异常路径。
3. 运行时内存：与系统 owner 评估常驻服务改为从预先初始化的进程 fork 的可行性和收益（约 15 MB 的私有脏页属于此类）；链接布局方向收益小，暂不推进。
4. 动态符号表：以 gRPC 为对象做 version script 包级 A/B。
5. Kernel DCE：同源构建，对比 vmlinux 体积。
6. ICF 缺陷的上游报告：复现材料和主线补丁已就绪，研究阶段结束后决定是否提交。
7. Kernel 适配 LLD：工程已结项，提交 Kernel owner 审批；设备端 kdbus 功能测试按 owner 安排进行。

## 风险与需要的支持

- **验证平台：** TV 镜像尚未完成 LLD 适配，目前结论都基于 Tizen headed RPi4，迁移到 TV 时需要复核。
- **需要 owner 决策或确认：**
  - 产品是否需要设备端栈回溯（决定 unwind 表缩减能否推进）；
  - 全部产品 CPU 是否支持硬件除法 `idivt`；
  - TFLite 两个库内嵌的 TFLite 版本是否相同；
  - Chromium 构建能否采用减少重定位的选项（Chromium 使用自带的 LLD，不受 Tizen LLD 改动影响）；
  - 常驻服务能否改为从预先初始化的进程 fork，使重定位后的页可以共享（系统 owner；涉及约 15 MB 私有脏页）；
  - kdbus 中间链接改用 LLD 是否可以合入，以及能否接受这类小规模链接的耗时和内存代价（Kernel owner）。
- **资源：** Kernel DCE 需要在内网大机器上构建；真机验证需要 RPi4 的固定时间窗口。

## 证据等级说明

| 等级 | 含义 |
| --- | --- |
| E1 | 机制、源码或全镜像静态普查 |
| E2 | 组件受控 A/B：先精确复现原始产物，再只改一个变量重链 |
| E3 | 包级构建，或镜像配对的静态比较 |
| E4 | 包级构建加隔离 QEMU 功能验证，或本地原型加完整回归测试 |
| E5 | RPi4 真机配对测量 |

目前没有任何方案达到 TV 产品验收。
