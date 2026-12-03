# QuickBuild 1246354：enlightenment 构建失败根因调查

> **2026-12-02 阶段更新：** [ARMv7l 产物验证](armv7l_validation/REPORT.md)确认子任务 1246358 的 1,006 个包全部成功，Guarded GC 提交存在于发布的 ARMv7l LLVM RPM；但父任务没有发布 headed ARMv7l 镜像，镜像级收益验证为 **BLOCKED**。五组 RPM 仅有跨 Base 环境的组件级观察值，不能归因于 GC。enlightenment AArch64 包级重试按[准入报告](package_retry/REPORT.md)维持 **BLOCKED**，待 CI/组件 owner 协助。以下为原始失败调查结论，按当时证据保留。

## 结论

**首个导致构建失败的事件是 `%check` 阶段的一项 Google Test 断言失败，而非编译或链接错误。** `enlightenment-tests` 已成功链接并安装；随后 1,617 项测试中 1,616 项通过。失败项 `EProfileSummary.DirectPresentationSlowFrameRootCauseAndTraceExport` 在 `tests/tc-e_profile_summary.cpp:801` 要求导出的 trace 包含 `"validity":"not_executed","streak":2`，实际未找到该字符串。RPM 因测试进程返回失败而在 `%check` 退出。

**Guarded GC 补丁的新增默认开启分支不是这个 AArch64 目标的直接触发路径。** 本地保存的补丁只对 `EM_ARM`、`ELF32LEKind` 生效；该构建是 `aarch64`。此外，本包的 `LDFLAGS` 已显式包含 `-Wl,--gc-sections`，会被补丁的显式选项保护条件排除。现有日志仍不足以解释 trace 缺项的具体机制，也不足以确认 QuickBuild 安装的 `ld.lld` 二进制对应哪个源码提交。**GC side effect：未证实；该补丁直接导致此失败：按已检查的代码路径不成立。**

| 判断 | 状态 | 依据 |
|---|---|---|
| 首个致命失败定位 | PASS | `%check` 中上述断言，日志 4779–4783 行；RPM 失败 7591 行 |
| 编译及链接完成 | PASS | Ninja 进入安装阶段并安装测试程序，随后执行 `%check`；日志 2360、2398、2413、2684 行 |
| 完整编译 / 最终链接 argv | UNKNOWN | Ninja 日志仅打印 `Compiling` / `Linking target` 摘要；构建目录未在本机留存 |
| 使用 LLD 22.1.8 | 部分证实 | Meson 检测到 `aarch64-tizen-linux-gnu-clang[++]` 与 `ld.lld 22.1.8`；目标最终 `execve`、可执行文件路径和 SHA-256 未留存 |
| `--gc-sections` 生效 | UNKNOWN | RPM shell 环境中已配置；缺最终 argv、link map 和输出 ELF 节清单，不能证明该目标实际进行了 section GC |
| 与 QuickBuild 1246357 的同条件比较 | BLOCKED | 当前命令行访问该页面跳转登录；未取得该构建的 enlightenment 日志、源码身份与依赖清单 |
| Guarded GC 补丁直接触发 | 不支持 | 本地补丁仅对 ELF32 little-endian ARM 且无显式 GC 选项的链接进入新分支；本包为 AArch64 且配置显式 GC |

## 构建与失败证据

- 原始输入：`logs/enlightment.log`，SHA-256 `334bf5a0fd10f3533da4f6766cbc6eac9516a238936a155a0b4af467a9ba8627`。本报告未修改该文件。
- 构建架构：日志 2–3、495–496、557–558 行均指向 `aarch64`；CFLAGS 含 `-march=armv8-a+fp+simd+crc+crypto -mtune=cortex-a53`（512 行）。本次失败不是 ARMv7l 包。
- 包版本：`enlightenment-0.20.0-tz11_5.1.1`（9 行）；源码通过 `enlightenment-0.20.0.tar.bz2` 解包（501–506 行）。日志未给源码包内容哈希或源码提交。
- 基础仓库：`tizen-base-toolchain_20261202.015542`（10 行）。构建根中记录 `llvm-22.1.8-3.1`、`clang-22.1.8-3.1`（208、214 项，日志 399 行附近）；这只是 RPM 版本，不能代替 LLVM VCS/二进制哈希。
- 构建配置：日志 512–517 行导出 CFLAGS/CXXFLAGS/LDFLAGS；LDFLAGS 为 `-Wl,-z,relro,--as-needed -Wl,--gc-sections`。日志 545–547 行将 LDFLAGS 保留并执行 `meson setup builddir --reconfigure ... -Dtests=true`；671 行执行 `ninja -C builddir install`。Meson 555–558 行识别 C/C++ linker 为 `ld.lld 22.1.8`。
- 日志 2360 行显示 `Linking target tests/enlightenment-tests`，2413 行显示安装该文件。没有 `ld.lld: error`、`undefined symbol`、`discarded section` 或重定位错误。
- 日志 4779–4783 行为首个致命事件：

  ```text
  [ RUN      ] EProfileSummary.DirectPresentationSlowFrameRootCauseAndTraceExport
  ../tests/tc-e_profile_summary.cpp:801: Failure
  Expected: (std::string::npos) != (trace.find("\"validity\":\"not_executed\",\"streak\":2")), actual: 18446744073709551615 vs 18446744073709551615
  [  FAILED  ] EProfileSummary.DirectPresentationSlowFrameRootCauseAndTraceExport (54 ms)
  ```

- 日志 7583–7591 行总结 1,617 项测试、1 项失败，并显示 `Bad exit status ... (%check)`。

较早的 `e20-test-harness.spec` 打开失败提示（2660–2680 行）来自两个 rootstrap checker；它们均继续报告 `SUCCESS`，随后进入 `%check`，并非这次 RPM 退出的直接原因。日志中的其他 `ERROR` 文本属于通过的测试或输出内容；不能按关键字把它们误判成构建致命错误。

## Patch 路径与 GC side effect 排查

本地保留的 Guarded GC 源码提交为 `83fc3e2a800afcbf298ecf13e870a3a74dc546e9`，父提交 `2c661e1c3976c8108987e05049af5cafd665a18d`，Change-Id `Ifb55a3c47faf03033d980f6021c9be134d624bd2`。检查 `experiments/phase3b-quickbuild/repository.git` 中该提交的 `lld/ELF/Driver.cpp`：新增默认 GC 仅在 `m == EM_ARM && k == ELF32LEKind`，普通最终链接、无自定义脚本/特殊输出模式、且 `!args.hasArg(OPT_gc_sections, OPT_no_gc_sections)` 时启用。它还将默认模式下 `start-stop-gc` 的默认值设为 `nostart-stop-gc`。补丁附带的 ARM lit 测试覆盖 constructor、`__start_/__stop_`、`KEEP`、`SHF_GNU_RETAIN`、显式开关优先级、部分链接及自定义脚本。

本次 AArch64 构建同时不满足架构和“没有显式 GC 选项”两个条件。因而这些注册表与特殊链接模式的**新增默认 GC** 风险，不构成本次测试失败的直接解释。包原有显式 `--gc-sections` 是否影响测试行为，仍需最终链接 argv 和输出 ELF 证实；不能由单项字符串断言失配推断出符号或 section 被丢弃。日志没有相应的链接诊断。也不能仅由本地提交推定 QuickBuild 1246354 的 LLVM RPM 确实采用了该提交。

## Baseline 对照的边界

项目内可直接读取的 `experiments/guarded_relr_image_validation/1245047/logs/reference/enlightenment.buildlog.txt.gz` 与 `.../candidate/enlightenment.buildlog.txt.gz` 均记录同名测试通过；包版本也为 `0.20.0-tz11_5.1.1`。但它们是 **ARMv7l** 构建，基础仓库分别为 `20261126.003222` 和 `20261201.012629`；reference 的 Meson 还识别 `ld.bfd 2.43`，candidate 才识别 `ld.lld 22.1.8`。另一个 `evidence/logs/enlightenment.buildlog.txt.gz` 是更早的 ARMv7l `0.20.0-tz11_4.4.3`。这些日志不能代替用户指定的 AArch64 QuickBuild 1246357 Baseline，也不能证明本次断言是新引入或已有波动。

访问 `https://quickbuild.tizen.org/build/1246357` 时，当前命令行会收到跳转到 `../signin?...` 的 HTTP 302。因缺同一构建上下文中的 Baseline 日志及源码/依赖元数据，**源码内容、完整依赖版本集合、CFLAGS/CXXFLAGS/LDFLAGS、同名测试结果均为 UNKNOWN**。尤其不能仅凭相同包版本认定 tarball 内容与测试代码相同。

## 最小复现与修复建议

目前不满足“已确认 GC Patch 问题”的前提，因此**不修改 LLD 补丁，也不做无依据的 GC 开关 A/B**。优先按以下顺序取得最少证据并缩小失败机制：

1. 从 QuickBuild 1246357 导出 **同架构 enlightenment 的完整 buildlog**，以及两次构建的源码包 SHA-256、源提交、仓库快照、build-dependency NEVR 清单、LLVM RPM VCS 与 `ld.lld` SHA-256。若 Baseline 同样失败，该失败不能归因于 Guarded GC；若通过，再检查具体输入差异。
2. 从 1246354 保留的 Meson/Ninja 构建目录导出 `build.ninja`、`meson-logs/meson-log.txt`、`compile_commands.json`，运行只读的 `ninja -C builddir -t commands tests/enlightenment-tests` 取得目标完整编译和最终链接 argv；若使用响应文件，同时保存其内容与哈希。若构建目录已清理，在**只重建该包**的隔离复现中加 Ninja verbose 或 `execve` 采集。
3. 保持源码、依赖、QEMU、测试环境一致，限时重复运行单一用例：`enlightenment-tests --gtest_filter=EProfileSummary.DirectPresentationSlowFrameRootCauseAndTraceExport`，保存每次实际 trace JSON、退出码和耗时。比较期望键值、streak 的状态转移及测试代码 801 行上下文，以区分确定性语义差异和时序波动。
4. **仅当**匹配 Baseline 通过、输入身份一致、且链接差异定位到 GC 时，使用同一批 `.o`/库输入和同一 LLD 做最小目标级 `--gc-sections`/`--no-gc-sections` 重链，保存 link map 与 `--print-gc-sections` 输出，检查相关注册表、构造函数、隐式引用和 trace 生成路径。修复应针对被证明的目标或引用关系；不能全局关闭 GC。

可审计的最小修复取决于该复现结果。若同样输入下仅测试时序造成字符串断言不稳定，应在 enlightenment 测试用例中固定状态推进及 trace 生成条件，再验证原有期望语义；不要跳过该用例。若明确找到被显式 GC 丢弃而运行时仍需的注册节，应在拥有该节的目标中加入真实的可达引用，或对经确认的元数据使用 `SHF_GNU_RETAIN`/链接脚本 `KEEP`，并单独检查 `__start_/__stop_` 行为。只有证明本地 Guarded GC 分支在目标架构和实际 argv 中被执行，才考虑修改 LLD 的 guard。以上均是**条件性修复方向，不是已确认的根因或已实施的修改**。

当前已知影响是 `enlightenment` AArch64 RPM 的 `%check` 和依赖该 RPM 的 QuickBuild 结果；对已链接的生产 ELF、ARMv7l 镜像及其他包的运行时影响均为 UNKNOWN。后续回归至少应覆盖同一 AArch64 包的单项用例重复运行、完整 `%check`、同源码同依赖的 Baseline/Candidate 对比，以及 ARMv7l 原补丁 lit 用例中的构造函数、注册表和显式开关优先级。

### 需要补充的原始证据

最关键的是 **QuickBuild 1246357 的 enlightenment buildlog** 和 **1246354 的 `build.ninja`/最终链接命令**。前者用于判断是否发生回归，后者用于证实 GC 是否实际作用于失败测试目标。若服务端已清理构建目录，则提供目标包的 source RPM、完整依赖锁定清单和两版 LLVM RPM，以便包级隔离复现。

## 本次只读证据命令

```bash
sha256sum logs/enlightment.log
rg -n -C 5 'DirectPresentationSlowFrameRootCauseAndTraceExport|--gc-sections|ld.lld|FAILED|Bad exit' logs/enlightment.log
rg -n 'undefined symbol|undefined reference|discarded section|relocation|ld.lld:|Linking target tests/enlightenment-tests' logs/enlightment.log
git -C experiments/phase3b-quickbuild/repository.git show phase3b-gc -- lld/ELF/Driver.cpp
git -C experiments/phase3b-quickbuild/repository.git show phase3b-gc:lld/test/ELF/tizen-arm-default-gc.s
curl -IL --max-time 15 https://quickbuild.tizen.org/build/1246357
```

**最终判断：构建失败机制已定位到 `%check` 的 trace 断言；trace 缺项的底层原因 UNKNOWN；Guarded GC 新代码路径直接造成该 AArch64 失败不受现有证据支持。** 保留 QuickBuild 失败状态，先取得匹配 Baseline 与完整链接证据，再决定是否需要任何修复。
