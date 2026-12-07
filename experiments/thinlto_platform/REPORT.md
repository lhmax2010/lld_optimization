# Tizen ARMv7l ThinLTO 包级适配与 A/B 验证

状态：**包级构建及 ThinLTO 后端确认 PASS；平台默认启用 BLOCKED。**

## 范围与输入

本轮只使用现有 GBS 依赖根、Clang/LLD 22.1.8、原 SRPM 源码和原 spec。三组源码输入分别是 nsjail 3.0.20210707、libphonenumber 7.0.6 和 lightweight-web-engine 1.5.11。LWE 产出独立的 profile_common 和 profile_tv 运行包，因此测量覆盖四个运行 RPM，但仅有三个不同的可重链源码包。TTS `libsmt` 的 SRPM 只封装预编译二进制，不适合 ThinLTO 单变量重链；同快照 json-c/libpng 源码仓库请求返回 404，未换用另一快照凑数。详见 `source-repository-availability.json`、`toolchain-and-dependencies.json`、各包 `inputs.json`。

当前 Tizen 证据：Phase 1 编译日志中 tpk-backend 有实际 `-flto` 编译及链接命令；这不能代表全镜像默认启用。已验证的 LWE 依赖根中，`rpm --eval 'using_lto=%{?using_lto} lto_cflags=%{?_lto_cflags}'` 两项均为空，LWE 的 `using_lto` 是 spec 内局部定义。三组本轮 Baseline 的实际命令和对象格式才是对应包的依据：nsjail、libphonenumber 均未启用 ThinLTO；LWE 的 CMake 命令中早期 `-flto` 被后置 `-fno-lto` 覆盖，Baseline 主引擎对象是 ARM ELF。`-Os`、`-O2` 等原包配置保持原样。

## 包级启停与构建方法

各 `spec-switch.diff` 增加默认关闭的 `%{?thinlto_experiment}` 分支。Candidate 以 `--define 'thinlto_experiment 1'` 在 CFLAGS、CXXFLAGS、LDFLAGS 后附加 `-flto=thin`；Baseline 不定义该宏。双方共同使用 `-Wl,--thinlto-jobs=1` 控制 backend 并行度，并共同使用 `-j1`。隔离所需的 Kafel `--no-same-owner` 和 LWE Ninja `-d keeprsp` 也对两侧一致。源码归档、优化等级、普通链接输入、strip/debuginfo 流程均不改动。详情见 `METHOD.md`、`prepare_and_build.py` 和 `command.json`。

LWE 有一项必要的包内适配：其 CMake 配置在 Tizen 下**刻意把 `-fno-lto` 放在最后**，注释称历史上 LTO 曾触发 GC 错误。第一次 Candidate 仅用环境变量时，主引擎对象仍是原生 ELF，已停止且证据保存在 `lwe/invalid_late_fno_lto/`，不得计入结果。修正 Candidate 仅在宏启用时应用 `lwe/enable-thinlto-main.patch`，移除主引擎编译/链接标志列表最后两个 `-fno-lto`；第三方禁用 LTO 的设置保留。`lwe/effective-candidate-spec.diff` 记录候选 spec 与已建 Baseline 的额外差异。这是使 ThinLTO 生效所必需的配置开关，同时意味着 LWE 需要专门的 GC/功能回归，不能只看体积。

构建在 rootless Bubblewrap 私有 user/PID/network/mount namespace 中进行，现有 GBS 根只读挂载；没有系统级宏、工具链或仓库改动。实际执行的跨工具位于 `/emul/usr/bin/`，三个根的 Clang/LLD 22.1.8 二进制哈希相同：`clang-22` 为 `796d9c4650490199a50af32f3f1d56aa5e37f5516b6c6f959d4995dcd016325f`，`lld` 为 `9ecd1893b14dd19d8ffb8b582e48c1a4f1019b45019e1851e227c55b9ba57405`。根内 `/usr/bin/` 另有不同哈希的宿主工具副本，不能与实际跨工具混淆。依赖根分别有 118、154、441 个已安装 RPM；完整 NEVRA 和清单哈希见 `toolchain-and-dependencies.json`。

实际 `execve` 记录最终使用 `/emul//usr/bin/lld`。nsjail 与 libphonenumber Candidate 对象已确认为 LLVM IR bitcode；诊断性重链使用相同输入生成 ThinLTO `.index.bc` 和 ARM 原生 backend cache 对象，且不替换 RPM 产物。对应缓存分别有 18/28 个对象，ELF 头全部核对为 ARM ELF32。LWE 主引擎对象也已确认为 LLVM IR bitcode（`lwe/analysis/override-discovery.json`）；TV 与 common 最终链接均实际调用上述 LLD，且与原生 ARM 第三方静态归档混合链接成功。两组 Ninja 命令和响应文件逐条归一化后，差异只剩加入 `-flto=thin` 与移除主引擎末尾 `-fno-lto`，见 `lwe/analysis/command-audit.json`。LWE 的 common/TV 诊断重链均退出 0，各自产生 ThinLTO `.index.bc`；缓存中合计生成 2,782 个 ARM backend 对象、745,243,616 B。全部缓存对象的 ELF 头已核对为 ELF32 little-endian ARM，见各包 `thinlto/backend-summary.json` 和 `backend-object-validation.json`。缓存对象数可能跨目标复用，不是独立模块数量。

静态归档兼容性只在本轮具体输入上成立：nsjail 的 Kafel 归档成员为原生 ARM ELF，libphonenumber 的测试归档成员为 LLVM bitcode，LWE 的 `libescargot.a` 样本成员为原生 ARM ELF（`lwe/analysis/mixed-archive.json`）；相关目标都成功链接。这不能推广为所有混合归档或插件组合均兼容。

## 已完成的量化结果

以下是**包级 ELF/RPM 文件字节数**；不代表系统 PSS、启动性能或镜像压缩收益。更完整的节、PT_LOAD、RPM、SHA-256 数据见各包 `analysis/raw.json`、`analysis/comparison.csv` 和汇总 CSV。

| 包或 ELF | Baseline | ThinLTO | 差值 | 说明 |
|---|---:|---:|---:|---|
| nsjail 主 RPM | 118,788 B | 118,692 B | -96 B | 单包净减少 0.08% |
| nsjail ELF | 411,780 B | 411,064 B | -716 B | `.text` 138,744 → 138,208 B |
| libphonenumber 主 RPM | 784,144 B | 780,532 B | -3,612 B | ABI 导出不一致，不能据此推广 |
| libgeocoding.so.7.0 | 6,734,100 B | 6,730,020 B | -4,080 B | `.text` 5,460 → 5,160 B |
| libphonenumber.so.7.0 | 493,784 B | 446,164 B | -47,620 B | `.text` **增加** 5,196 B；文件缩小主要来自动态符号/字符串表 |
| LWE common 运行 RPM | 3,466,352 B | 3,490,328 B | **+23,976 B** | 体积回退 0.69% |
| LWE common 主库 ELF | 10,078,772 B | 9,843,912 B | -234,860 B | `.text` **增加** 36,268 B |
| LWE TV 运行 RPM | 3,443,692 B | 3,468,460 B | **+24,768 B** | 体积回退 0.72% |
| LWE TV 主库 ELF | 9,984,592 B | 9,755,156 B | -229,436 B | `.text` **增加** 38,416 B |

nsjail A/B 构建墙钟为 38.20/39.27 秒，0.1 秒采样的进程树 RSS 求和峰值为 238.0/243.6 MB。libphonenumber 为 94.72/88.53 秒及 456.6/544.4 MB。顺序与缓存状态不同，墙钟差值只作资源记录，不能当作因果构建提速；RSS 求和会重复计入共享页且可能漏掉瞬时峰值，不是精确 cgroup 峰值。所有原始时间、哈希与 RPM 路径见 `result.json`。

LWE A/B 构建墙钟为 2,206.16/2,598.76 秒，进程树 RSS 求和采样峰值为 1,766.5/1,754.4 MB。单次顺序构建观测到 Candidate 多用约 392.6 秒；温度、缓存与首次生成状态未随机化，不能把这个差值当作稳定的构建回退幅度。LWE common/TV 两个运行 RPM 内所有 ELF 文件合计分别减少 239,704/234,296 B，但 `.text` 合计分别**增加 53,560/55,708 B**，压缩后的运行 RPM 分别增加 23,976/24,768 B。主库 ELF 缩小与 `.dynsym`、`.dynstr`、`.ARM.exidx` 缩小同时发生；RPM 压缩和其他打包字节使 ELF 减少量不能直接对应 RPM 收益，更不能对应系统内存收益。

## ABI、功能和风险

nsjail 的导出符号、SONAME、DT_NEEDED、要求的版本集合及所检查的 RELRO、GNU_STACK、PT_LOAD 权限、TEXTREL 属性保持一致。独立 rootless QEMU loader 的 `nsjail --help` 每侧三次退出 0；namespace/seccomp/cgroup/Smack 完整安全功能和真机行为 **NOT_TESTED**。

libphonenumber 的 SONAME、DT_NEEDED、要求的版本集合和上述安全属性一致，但 ThinLTO 移除 **332 个弱动态导出**，新增 2 个弱导出；严格导出 ABI 检查 **FAIL**。完整名称在 `libphonenumber/analysis/export-diff.csv`。双方在隔离 QEMU 上三次独立 `dlopen` 均成功，完整现有 `libphonenumber_test` 双方均 298/298 通过；这些测试不能证明外部消费者不依赖被移除的弱导出。该包默认启用 ThinLTO 应保持 **BLOCKED**，需组件 owner 明确导出契约并做消费者测试。第一次单库探针误报是由于未先以 `RTLD_GLOBAL` 加载 libphonenumber，已保留失效记录并用双库探针纠正。

LWE 的 TV/common 运行库中合计有 1,802 个按 ELF 文件计数的弱动态导出消失（包含两个 profile 的重复库），新增 4 个弱导出；没有观测到强导出消失。主库分别消失 715/695 个弱导出。SONAME、DT_NEEDED、要求的符号版本、RPATH/RUNPATH 和所检查安全属性维持一致，但严格导出 ABI **FAIL**；完整清单见 `lwe/analysis/export-diff.csv`。两侧 common 主库在隔离 QEMU 中各三次独立加载通过。LWE 业务、GC 语义、C++ 异常展开、设备 UI/JS/网络/媒体均 **NOT_TESTED**。原 CMake 注释明确说明 Tizen 上 LTO 曾有 GC 问题，当前静态与加载测试无法消除这一风险。LWE 运行 RPM 净增大，因此不建议继续扩大这个包的 ThinLTO 实验。

| 源码包 / 运行包 | BUILD | ThinLTO 生效 | 严格 ABI | 安全属性 | 隔离功能检查 | 产品准入 |
|---|---|---|---|---|---|---|
| nsjail | PASS | PASS | PASS | PASS | `--help` 3/3；完整安全功能 NOT_TESTED | BLOCKED |
| libphonenumber / libgeocoding | PASS | PASS | **FAIL：弱导出变化** | PASS | 298/298 单测及 loader 3/3 | BLOCKED |
| LWE common / TV | PASS | PASS | **FAIL：弱导出变化** | PASS | common loader 3/3；业务 NOT_TESTED | BLOCKED |

这里的“安全属性 PASS”仅指 ELF 静态硬化属性未回退：GNU_RELRO、GNU_STACK、PT_LOAD 权限/对齐、TEXTREL 与动态标志。它不代替 nsjail 安全功能、LWE GC 行为或真机功能验收。隔离 QEMU 用同一依赖根中的目标 loader/libc，不代表产品设备性能、内存或全业务行为。

## 结论与平台方案

当前证据支持**包级、默认关闭**的 RPM 宏作为受控适配方式，回退只需不定义 `thinlto_experiment` 并按原包重建。禁止全局开启：nsjail 的收益极小，libphonenumber 与 LWE 都有弱导出 ABI 变化，LWE 运行 RPM 还出现体积回退，且有原包明示的历史 GC 风险。正式平台应用至少要求目标包的导出契约、异常展开、业务功能、安全行为和设备运行测试通过；可先请组件 owner 审核 libphonenumber 弱导出是否为公共 ABI，再对真正适合且有完整源码的其他包进行独立单变量评估。本轮未连接真机，也没有测量系统 PSS 或运行性能。

本轮完成的是 **ThinLTO 包级构建机制与所选组件的验证**，尚未完成全平台适配准入。四个运行 RPM 的样本来自三个 SRPM；本轮未取得第四个同快照且已验证可重链的源码包。这限制了对其他语言、构建系统和包类的外推。下一阶段只有在同快照源码可用、组件 owner 确认导出契约与 LWE 历史 GC 风险、并具备业务/异常展开回归入口后，才选择新的包级实验。暂不启动 QuickBuild 或全局 RPM 宏改动。

## 证据索引与复核命令

- 原始输入：各包 `baseline/inputs.json`、`thinlto/inputs.json`；依赖 NEVRA 和实际工具哈希：`toolchain-and-dependencies.json`。
- 完整原始构建命令：各侧 `command.json`；标准输出和真实进程 argv：各侧 `build.log`、`execve.log`。GitHub 交付版将大日志压缩为 `.gz`，本地原文件保留。
- ThinLTO backend：各包 `thinlto/backend-summary.json`、`backend-object-validation.json` 和 `diagnostic-*.log`；LWE 最终响应文件、Ninja 命令和归一化差异：`lwe/analysis/command-audit.json`。
- ELF、RPM、节和 ABI：各包 `analysis/raw.json`、`comparison.csv`、`export-diff.csv`；汇总 `rpm-summary.csv`、`elf-summary.csv`。
- 隔离测试：各包 `analysis/smoke.json`；libphonenumber 的 `analysis/gtest-results.json` 和完整测试日志。
- 复核统计可执行 `python3 experiments/thinlto_platform/summarize.py`、`python3 experiments/thinlto_platform/audit_lwe_commands.py`；原始文件及精选 GitHub 交付文件分别由 `SHA256SUMS`、`PUBLISHED_SHA256SUMS` 绑定。诊断重链与 QEMU 测试的实际 argv 均在相应 JSON 中。
