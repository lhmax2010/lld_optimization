# Dali3 adaptor · Safe ICF ARM EHABI v2

## 1. 冻结输入

实验使用 Unified `20261214.135307` 和其 `build.xml` 指定的 Base `20261214.053108`，项目配置 SHA-256 为 `4f9f17e1e3aa7d97b4018c7925491502882c3c1b767735e7b8bb3df1b9d4d489`。源包为 `dali3-adaptor-3.0.0-1.src.rpm`，源码提交为 `d83b5df23341f62d9860d1fd5eff81c8a8f592d9`。459 个构建依赖的 NVR 与官方成功日志逐项匹配，其中 430 个按 SHA-256 复用，补充下载 29 个。10 个非调试发布 RPM 全部通过快照元数据 SHA-256 校验。GBS 使用这对本地冻结仓库。[输入摘要](freeze-summary.json) · [依赖与 URL](frozen-inputs.csv) · [发布参考 RPM](published-rpms.csv) · [官方成功日志](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261214.135307/builddata/buildlogs/standard/armv7l/succeeded/dali-adaptor.buildlog.txt)

[T2](step0/REPORT.md) 已识别发布版加速 LLD 为 `95c7d1dad5a48978671416e329a63ba3140a40818f8cfa30394319c0667d2792`。默认 ICF 关闭。本次包级 Baseline 仍须使用实际 execve 确认这枚二进制。

## 2. 构建口径

Baseline 使用原版 spec、ARMv7l、单个 GBS 包构建线程、原发布的 `make -j8`。宿主 LLD 从 `llvm-22.1.8-1.8.src.rpm` 展开的源码开始，按 spec 顺序应用四个打包补丁。L0、L1（追加 03）、L2（继续追加 04、05、05b）复用同一 CMake/Ninja 构建树。宿主构建采用 x86-64 静态链接、Release `-O2`、ThinLTO，禁用依赖宿主缺失静态库的可选库，连同其他宿主差异由 L0 对每个最终链接的字节复现门槛约束。[构建脚本](build_lld.sh) · [LLVM 输入 URL 与 SHA](step0/public-inputs.tsv)

隔离 GBS 与宿主 LLD 构建并行开始。CMake 配置预检先遇到仓库外已保存的 CMake 启动器无法导入 Python 模块，改用该副本的独立 CMake 二进制。随后修正规程中的 linker 选项，确保首次编译器探测也使用 LLD。实际 Ninja 编译只启动一次。在 Baseline 门槛失败后中断 L0，Ninja 最后一条进度为 `1869/2205`，退出码 130。L1、L2 及 L2 `check-lld` 均为 `NOT_TESTED`。[宿主构建摘要](host-lld-summary.json)

## 3. Baseline 发布复现门槛 · FAIL

原版 GBS 构建退出码为 0，生成的 10 个非调试 RPM 与参考 RPM 清单一致。运行时 ELF 有 9/10 与发布 RPM 逐字节一致。唯一差异位于 `usr/lib/libdali3-adaptor.so.3.0.0`。

| 证据 | 结果 |
|---|---|
| 差异节 | `.text`、`.rodata`、`.data`、`.data.rel.ro`、`.gnu_debuglink` |
| 差异程序头及对应文件范围 | `1:LOAD`、`2:LOAD`、`3:LOAD`、`4:LOAD`、`7:GNU_RELRO` |
| execve 中识别的实际链接 | 14 条均使用 `/emul//usr/bin/lld`，SHA-256 `95c7d1dad5a48978671416e329a63ba3140a40818f8cfa30394319c0667d2792` |
| L0 输入登记 | 7 条已登记可定位产物，7 条未能从留存目录规则定位产物。完整输入闭包尚未验证。 |

证据保留了每个运行时 ELF 的双侧 SHA-256、差异节和段，以及原始构建日志和 execve 记录的 SHA-256。按任务书在列出差异后结束，原因归因留为 `UNKNOWN`。[逐 ELF 核验](baseline-elf.csv) · [构建及链接器摘要](baseline-summary.json) · [已登记链接](baseline-link-inventory.csv)

## 4–5. Candidate 与验证 · NOT_TESTED

L0 逐字节等价重放、可选 L1 误合并审计、Candidate RPM 构建及 argv 审计、体积 A/B、合并审计、严格 ABI、强符号解析、QEMU 双次 `dlopen`、H1 异常探针及组件渲染均为 `NOT_TESTED`。本轮没有形成可归因的 Safe ICF v2 包级收益。

## I-1b 第 1 步 · A 类，编译时钟使 Baseline 不可复现

`dali/public-api/dali-adaptor-version.cpp:31` 把 `__DATE__ " " __TIME__` 写入 `Dali::ADAPTOR_BUILD_DATE`，对应 `dali-adaptor-version.cpp.o`。两侧符号地址同为 `0x20e9e4`，所指 C 字符串均为 21 字节（含 NUL），发布版是 `Dec 14 2026 15:53:21`（`0xb8b9d`），本地是 `Dec 19 2026 02:24:13`（`0xaaa80`）。从两侧 `.rodata` 各删除该符号所指的字符串后，剩余字节完全一致。字符串在合并池中的位置改变，使两处之间的常量移动 21 字节。`.text` 的 3,296 个改动字、`.data` 的 16 个改动字和 `.data.rel.ro` 的 221 个改动字均为 `+21`，`.data.rel.ro` 另有一个直接指向时间戳的指针改动。两侧主库均为 2,205,408 字节，各节尺寸一致。[机器核验](i1b-diagnosis.json) · [完整节对比](i1b-sections.csv)

| 首个区段改动 | 双侧 debuginfo 定位 | 源文件或目标文件 |
|---|---|---|
| `.rodata` `0xaaa81` | `ADAPTOR_BUILD_DATE` 指向的字符串进入常量池 | `dali/public-api/dali-adaptor-version.cpp:31` |
| `.text` `0xdb0e4` | `TtsPlayerTizen` 析构函数范围内的字面量池 | `dali/internal/accessibility/tizen/tts-player-impl-tizen.cpp.o` |
| `.data.rel.ro` `0x20c608` | `gSingletonTypeInfoId` 的指针指向 `Dali::UiContext` | `dali/internal/adaptor/common/ui-context-impl.cpp:40` |
| `.data` `0x21558c` | `KeyLookupTable` 的首个字符串指针指向 `Menu` | `dali/internal/input/tizen-wayland/ecore/key-mapping-ecore-wl.cpp.o` |

发布 debuginfo RPM 来自同一 Unified 快照，其 SHA-256 与 debug 仓库元数据一致。两侧调试 ELF 均匹配各自的 `.gnu_debuglink` CRC32（发布 `6272fc38`，本地 `f8a7e3e5`）。本次诊断仅比较留存产物与下载的调试文件。由时间戳触发的差异满足 A 类放行条件，后续仍须单独通过 9 ELF 环境门槛与 14 条 L0 等价重放。[下载 URL 与 SHA-256](i1b-debug-inputs.tsv)

## I-1b 第 2 步 · 环境与 L0 等价门槛 PASS

用同一快照和原版 spec 在新隔离 GBS 根重建一次，退出码为 0。9/9 对照 ELF 再次与发布 RPM 字节一致。主库仍出现预期的时间戳相关差异。新增识别 CMake 子目录各自的工作目录后，14/14 最终链接的产物和 argv 均可定位。ARM wrapper 与真实的 14 条加速链接逐一对应，执行的 LLD SHA-256 为 `95c7d1dad5a48978671416e329a63ba3140a40818f8cfa30394319c0667d2792`。实际 LLD argv 已展开输入，本次记录中的 `@` 响应文件数为 0。[环境对照](i1b-baseline-elf.csv) · [链接输入登记](i1b-baseline-link-inventory.csv) · [构建及跟踪摘要](i1b-baseline-summary.json)

从原中断位置增量编译的 x86-64 静态 L0（SHA-256 `e1d80f8bbeb79dfd437fe50efd98c8ad2fb73897ac5b31de0ad2592a810f521b`）在同一只读 GBS 根中重放，14/14 输出与此次 Baseline 的原始未 strip ELF 逐字节一致。只替换链接器及输出位置，依赖文件写入隔离输出目录。[L0 重放摘要](l0-replay-summary.json) · [逐链接 SHA](l0-replay.csv)

第二次构建的主库调试信息与对应 CRC 匹配，字符串改为 `Dec 19 2026 03:04:22`。删去两个时间戳后，`.rodata` 再次字节一致。L1 和 L2 对同一只读输入均成功重链 14/14。L1 和 L2 重链时额外打开 `--print-icf-sections` 以保存合并组。[二次时间戳核验](i1b-second-timestamp.json) · [L1 重链](l1-replay-summary.json) · [L2 重链](l2-replay-summary.json)

## I-1b 第 4 步 · L0、L1、L2 编译 PASS

三个版本在原构建树依次生成，均为无 `PT_INTERP`、无 `DT_NEEDED` 的 x86-64 LLD 22.1.8。05 假定 04 的源码已有对第一个 `R_ARM_PREL31` 的 `d->value` 和隐式 addend 零值检查，公开的 04 缺这段历史前置条件。原补丁文件保持原样。补入 H1 已验证的前置检查后，L2 的 `ICF.cpp` 和相关测试文件与留存 H1 源码逐字节相同。宿主 Clang 对 `r_offset` 的 ELF64 模板实例化默认报窄化错误，H1 的 GCC 配置在此处发出警告。唯一一次宿主编译环境修复是在私有 CMake 构建中只为 `ICF.cpp` 追加 `-Wno-error=c++11-narrowing`，保留诊断与原来的 C++ 源码。[前置补丁](i1b-h1-exidx-prerequisite.patch) · [H1 源码核验](i1b-h1-source-match.tsv) · [宿主构建、版本与哈希](i1b-host-linkers.json)

## I-1b 第 3 步 · 静态改进成立，组件加载仍未达门槛

### 体积

以下比较使用同一批输入的未 strip 输出。14 个链接包括 10 个运行时 DSO 和 4 个构建期 `linker-test`。四个测试程序在本轮的总差值为 0。ELF 包含调试节，`PT_LOAD` 栏是程序头文件字节总计。[逐 ELF 数据及运行时 DSO 小计](i1b-size-ab.csv)

| 指标，14 个输出 | Baseline（B） | L2（B） | L2 − Baseline（B） | 变化 |
|---|---:|---:|---:|---:|
| ELF | 70,219,480 | 69,999,864 | −219,616 | −0.3128% |
| `.text` | 1,774,644 | 1,659,412 | −115,232 | −6.4932% |
| `.ARM.exidx` | 94,688 | 81,616 | −13,072 | −13.8053% |
| `.ARM.extab` | 219,988 | 128,916 | −91,072 | −41.3986% |
| `PT_LOAD` 文件字节 | 3,143,744 | 2,924,128 | −219,616 | −6.9858% |

| ELF 节省前 3 | ELF 差值（B） | `.text` 差值（B） |
|---|---:|---:|
| `libdali3-adaptor.so.3.0.0` | −154,656 | −65,624 |
| `libdali3-adaptor-gles.so` | −33,824 | −27,208 |
| `libdali3-adaptor-vulkan.so` | −28,816 | −20,740 |

运行时 RPM 体积为 `NOT_TESTED`。Baseline 主 RPM 使用 `cpio`、`xz 5T`，记录中主 DSO 经 `eu-strip --remove-comment` 生成独立 debuginfo。未建立可复现原 RPM 的完整 payload 及 header 重打包流程。RPM `Requires` / `Provides` 因而也为 `NOT_TESTED`。

### 正确性和加载

- **合并审计 PASS。** L2 2,311 对文本节合并全部为 `SAME`，其中 592 对涉及 extab。`DIFFERENT=0`，`UNPARSEABLE=0`，14/14 unwind 表可解析。L1 有 2,339 对，其中 36 对 `DIFFERENT`、0 对 `UNPARSEABLE`。O2 的 Dali3 输入集有 3,066 对 v2 文本节折叠，`.text` 减少 119,104 B。本次对象来自新的快照构建，合并数按各自输入解释。[L1 审计](i1b-l1-audit-summary.json) · [L2 审计](i1b-l2-audit-summary.json) · [unwind](i1b-unwind.csv)
- **严格 ELF ABI 对比 PASS，强符号闭包 FAIL。** 14/14 的 SONAME、有序 `DT_NEEDED`、版本需求、动态导出及其版本、RUNPATH、RELRO、BIND_NOW、NX、TEXTREL 和 `PT_LOAD` 权限一致。两侧各有 2,950/2,955 个强导入在自身依赖闭包解析，未解析集合完全一致。反馈插件的 3 个 `feedback_*` 符号由冻结快照的 `libfeedback.so.0` 导出，但该库未进入插件的 `DT_NEEDED` 闭包。应用 normal 与 GL window addon 各有一个导入，其定义在主库中均为 `LOCAL HIDDEN`。[ABI 对比](i1b-elf-abi.json) · [符号与提供方证据](i1b-runtime-blockers.json)
- **QEMU DSO 加载 FAIL，双方结果一致。** QEMU 8.2.2 私有环境按依赖顺序 `RTLD_NOW` 加载，Baseline 和 L2 各重复两次，每次均为 7/10。失败均是上述三个库的强导入无法解析，两边的诊断与输出哈希一致。GL 渲染为 `NOT_TESTED`。[各轮及实际载荷哈希](i1b-qemu-summary.json)
- **H1 异常探针 PASS。** 固定原有 `probe.o`、`callback.o` 和 H1 的 loader、libc、libstdc++、libgcc_s，用本次 L2 重链。实测 `CATCH=11,22 SAME=33,33 CALLBACK=44`（退出 0）、`TERMINATE=86`（退出 86）、`CANCEL=1,1`（退出 0）。[异常测试证据](i1b-qemu-summary.json)

**阶段结论 · PARTIAL。** 相同对象重链证明了 L2 在该样本上的静态减量，并通过输入级 EHABI 审计与 H1 异常行为验证。产品准入仍需关闭共有的强符号闭包与加载门槛，并核验实际运行时 RPM。
