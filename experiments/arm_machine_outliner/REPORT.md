# LWE common ARM Machine Outliner 单变量实测

**结论：完整 Baseline/Candidate RPM 构建 PASS，静态 ABI/安全检查 PASS，隔离 QEMU loader smoke PASS；主 RPM 压缩体积负优化。** `-moutline` 在 LWE common 的 1,391 条对象编译命令中真实生效，剥离后目标 ELF 减少 **291,072 B（2.8880%）**，但匹配构建的主 RPM **增加 79,904 B（2.306%）**。按本轮“没有明确净收益即停止扩大”的条件，**不纳入全局 LLVM Toolchain 默认策略，不开展 gRPC、QuickBuild 或设备测试**。实际业务、EHABI 异常传播和热点性能仍未验证。此前源码研究原文保存在 [RESEARCH_REPORT.md](RESEARCH_REPORT.md)；本报告仅记录本次实验。

## 范围与输入身份

仅测试 `lightweight-web-engine-1.5.11-1` 的 `liblightweight-web-engine.common-impl.so`，未测试 gRPC、设备、系统镜像。使用原有 LWE GBS 构建根作为只读 sysroot、原有 441 个依赖和单任务 Ninja。原 SRPM SHA-256 为 `0c39190450493279ecd3e719067df397f5ed5cf367ce3ef0b80234d8f6dfecc5`。两侧使用相同的已验证串行构建 spec，SHA-256 `f30155691b6545641573618c66eb6e1bfe31beb47e7f987496817861c661d941`；候选源码归档 6,801 个成员中只有 `build/starfish.cmake` 变化，[逐成员证据](source-diff-verification.json)和[完整 diff](candidate.diff)已保存。

真正编译主引擎代码的是 CMake 对象库 `starfish_object_library`，共享目标再链接该对象库。因此仅在 `TARGETNAME STREQUAL "lightweight-web-engine.common"` 时向该对象库追加 `-moutline`。TV 目标与其他链接参数不变；没有添加 GC、ICF、RELR、LTO、`-Oz` 或其他优化。[输入清单](baseline_run/input-manifest.json)、[前次依赖内容核验](prior_evidence/dependency-content-verification.json)。Clang 22.1.8 `/emul/usr/bin/clang-22` SHA-256 `796d9c4650490199a50af32f3f1d56aa5e37f5516b6c6f959d4995dcd016325f`；LLD 22.1.8 `/emul/usr/bin/lld` SHA-256 `9ecd1893b14dd19d8ffb8b582e48c1a4f1019b45019e1851e227c55b9ba57405`。本轮重算哈希与前次 [tool-identities.json](prior_evidence/tool-identities.json)一致。

## 构建方法、失效尝试与单变量证据

原 GBS 入口需要管理员身份为隔离 user namespace 写入 `0 0 65536` UID/GID 映射；这就是此前出现图形认证的原因，它不用于安装软件或更改系统设置。首次已认证的 GBS 调用在编译前因冻结仓库索引不可访问而返回 `no available repositories`；[原始日志](baseline_run/logs/attempt-online.log)已保存。准备了双方同样使用的 `--noinit` 离线命令，但之后图形认证连续被取消，因此没有继续使用 GBS 前端，也未继续弹出认证窗口。后续使用下述只读 GBS 构建根，以原 `rpmbuild -ba` 参数在 rootless Bubblewrap 内完成双方完整 RPM。

为取得可归因的目标级结果，将已验证 GBS 根只读绑定到 rootless Bubblewrap，在本实验目录中保存可写的 `out_tizen` 副本；`-j1` 只重建 common 目标。第一次诊断性 Baseline 因 CMake 读取 `$ENV{CXXFLAGS}` 而遗漏原 RPM 环境，实际末尾优化级别变为 `-O2`，该产物和日志保留在 `rootless/invalid_missing_gbs_env/`，**不参与 A/B**。随后从原 GBS [build.log](prior_evidence/gbs-build-flags.txt)恢复完整 CFLAGS、CXXFLAGS、LDFLAGS，两侧均按有效 `-Os` 重新生成同一路径的构建图。[最终 Baseline argv](rootless/baseline/argv.json)、[Candidate argv](rootless/candidate/argv.json)、[原 GBS 图对照](rootless/prior-build-graph-identity.json)。

最终 Baseline 未 strip ELF SHA-256 为 `53657aee112eb585d38b3bfc29ab72918a95765c1419804d78efbabc208f786b`，**逐字节等于**先前 GBS Baseline，也等于本轮完整 Baseline RPM 构建的链接产物。以相同 `eu-strip -R .comment` 和相同 debuglink 名称剥离后，大小逐字节等于原 RPM 中的 ELF，二进制比较仅 `.gnu_debuglink` CRC 四字节不同；这四字节不在 PT_LOAD 中。[剥离命令与哈希](rootless/baseline/strip-result.json)。Candidate 完整 RPM 构建的未 strip 链接产物也与目标级 Candidate 哈希 `77f8de5c40531664fc03d04d14df9a09a18a8c837ceddb7313bfe1417cc28cd7` **逐字节一致**。

两侧构建图均有 1,728 条目标及依赖命令，其中恰好 1,391 条改变；每条改变仅在 common 对象编译命令追加一个 `-moutline`，所有其他命令逐字一致。[逐条图差异](rootless/build-graph-diff.json)、[Baseline 完整命令（gzip）](rootless/baseline/target-commands.txt.gz)、[Candidate 完整命令（gzip）](rootless/candidate/target-commands.txt.gz)。两侧最终链接命令相同，保存的 `starfish.shared_library.rsp` SHA-256 均为 `77cccf4c7400a0872625a27bf2cd6ba10d515b6f4d12fdaed29946e34e0a9c0b`。Clang `-###` 先选中 ARM 端 `/usr/bin/ld.lld`；对 Candidate 做一次不改输入的隔离诊断重链后，[实际 execve](rootless/candidate/relink-execve.log)确认 qemu-cross 转调 `/emul//usr/bin/clang-22` 与 `/emul//usr/bin/lld`，两者哈希与上述前次 GBS 身份相同，重链 ELF 哈希也与保存的 Candidate 完全一致，[核验摘要](rootless/candidate/relink-verification.json)。用图中的实际 `Starfish.cpp` 编译命令执行 Clang `-###`，Baseline cc1 无 `-enable-machine-outliner`，Candidate cc1 有该参数；[Baseline cc1](rootless/baseline/cc1-dry-run.txt)、[Candidate cc1](rootless/candidate/cc1-dry-run.txt)。Candidate 的对象和 ELF 也实际产生 outlined helper，故不是仅配置了未生效的开关。两侧目标构建日志中各有 12 条相同的既有 warning/error 文本行，没有新增 Machine Outliner 诊断；完整日志均已保留。

## 体积与布局

单位 B，差值为 Candidate − Baseline。`packaged-like` 表示对本轮目标 ELF 使用同一 `eu-strip` 策略；完整 RPM 则来自两次匹配的 `rpmbuild -ba`。RPM 内主库大小恰好等于该 `packaged-like` 大小，只有 `.gnu_debuglink` CRC 字节因 debuginfo 文件不同而可能变化。

| 指标 | Baseline | Candidate | 差值 | 变化率 |
| --- | ---: | ---: | ---: | ---: |
| 未 strip ELF | 190,002,564 | 189,544,908 | -457,656 | -0.2409% |
| packaged-like ELF | 10,078,772 | 9,787,700 | **-291,072** | **-2.8880%** |
| `.text` | 6,428,924 | 6,109,360 | -319,564 | -4.9707% |
| `.ARM.exidx` | 231,216 | 237,736 | +6,520 | +2.8199% |
| `.ARM.extab` | 661,980 | 683,944 | +21,964 | +3.3179% |
| `.rodata` | 574,848 | 574,848 | 0 | 0% |
| `.dynsym` | 40,256 | 40,256 | 0 | 0% |
| `.dynstr` | 152,975 | 152,975 | 0 | 0% |
| `.rel.dyn` | 1,251,912 | 1,251,912 | 0 | 0% |
| PT_LOAD 文件字节合计 | 10,077,192 | 9,786,120 | -291,072 | -2.8884% |
| 主 RPM，匹配构建 | 3,465,304 | 3,545,208 | **+79,904** | **+2.3058%** |

完整 ELF 指标、节表及程序头：[Baseline](rootless/baseline/metrics.json)、[Candidate](rootless/candidate/metrics.json)、[对比](rootless/comparison.json)。只读 PT_LOAD 增 28,480 B，RX PT_LOAD 减 319,552 B，两个 RW PT_LOAD 文件大小不变；四段权限与 4 KiB 对齐不变。按每段完全映射的 4 KiB 文件页计算，容量为 2,464 → 2,393 页，**静态差 71 页**；这不是实测 RSS/PSS。PT_GNU_RELRO 仍存在，文件大小同为 661,032 B，`p_memsz` 因布局变化增加 256 B，不据此声称运行时私有页改变。未观察到 RELR 或普通动态重定位表大小变化。

### RPM 压缩与构建可比性

两次 `rpmbuild -ba` 均返回 0，单任务运行，使用相同原 spec、源归档除三行 `-moutline` 目标级 CMake 修改以外的相同成员、相同只读 GBS 构建根与 441 个依赖、Clang/LLD 22.1.8、宏、strip/debuginfo 策略。[Baseline 完整日志](rootless/package_baseline/full.log)、[Candidate 完整日志](rootless/package_candidate/full.log)、双方实际 [Baseline argv](rootless/package_baseline/full-argv.json) / [Candidate argv](rootless/package_candidate/full-argv.json) 与 [退出状态](rootless/package_baseline/full-exit.json) / [退出状态](rootless/package_candidate/full-exit.json)。两次包构建均有 119 条 warning 文本行且**逐行相同**，没有新增 Machine Outliner 构建警告。spec 没有 `%check` 阶段，因此 RPM 成功不等于业务测试通过。

[7 个子包的原始大小和哈希](rootless/rpm_analysis/paired-package-sizes.csv)显示主 common RPM +79,904 B，common debuginfo RPM +42,020 B；TV 主 RPM -160 B、TV debuginfo -252 B，debugsource -68 B，其他两个包 0 B。TV 等微小差值受构建时间元数据影响，不归因于 `-moutline`。[主包逐文件对照](rootless/rpm_analysis/paired-comparison.json)确认只有 `liblightweight-web-engine.common-impl.so` 的内容摘要改变，`Requires`/`Provides` 以及文件权限、所有者、软链接目标相同。两次包构建的文件 mtime 仍有差异，故 **79,904 B 是观察到的匹配构建 RPM 差值，不宣称精确到每字节的纯选项因果值**。此前旧 Baseline RPM 为 3,464,984 B，与本次新 Baseline 差 320 B，进一步表明时间元数据存在小幅扰动。

为检查体积反转是否来自压缩性，单独对两份 RPM 载荷主库执行同一 XZ preset 5：3,141,064 B → 3,220,220 B，**增加 79,156 B**，[脚本与原始结果](rootless/rpm_analysis/target-xz5-comparison.json)。这是独立压缩诊断，**不是** RPM payload 大小；其方向和量级与主 RPM +79,904 B 一致，表明本次机器码提取虽减少未压缩代码，却降低了此库在现用 XZ 类压缩下的压缩率。其他包级结论不从这项单文件诊断外推。

## outlined 代码、ABI、安全与 EHABI

Candidate 有 10,376 个本地 outlined helper 符号；`OUTLINED_FUNCTION_*` 名称会在不同对象中重复，故不能用 514 个唯一名字冒充 helper 总数。反汇编识别到 **82,087 条 `bl`** 和 **1,289 条 `b`** 转向 helper，Baseline 均为零。[调用点计数和样例](rootless/candidate/outlined-calls.json)。新增控制流可能带来热点运行性能回退，尚未测量。

静态 ABI/安全核验通过：ELF32 little-endian ARM EABI soft-float 身份相同；1,379 个导出符号的名称、类型、绑定、可见性与版本相同；36 个版本需求和全部 DT_NEEDED 相同；两侧都无 SONAME；PT_LOAD 数量、权限与对齐相同；GNU_STACK 仍不可执行，GNU_RELRO 保留，无 TEXTREL。R_ARM_RELATIVE 均为 154,515，其他动态重定位类型及数量也相同。[动态重定位计数](rootless/relocation-types.json)、[完整只读输出](rootless/candidate/)。

EHABI `.ARM.exidx` 条目 28,902 → 29,717。所有 10,376 个 helper 地址均由以 outlined helper 开始的 exidx 范围覆盖；10,267 个落在可展开规则下，109 个落在显式 `cantunwind` 规则下。[覆盖核验](rootless/candidate/ehabi-helper-coverage.json)。反汇编显示这 109 个 `cantunwind` helper **没有 `bl`/`blx` 调用指令**，[原始筛查](rootless/candidate/cantunwind-helper-calls.json)；这是有限静态证据，**不能替代真实异常传播和栈回溯测试**。

## 运行与构建开销

使用前次固定 QEMU、Tizen loader/libc 和配套库，在私有网络/PID 命名空间中对双方各运行 3 个独立进程；每进程 3 轮 `dlopen`/`dlinfo`/缺失符号/`dlclose`，均正常退出。[执行 argv、哈希及原始日志](rootless/runtime/result.json)。这是 **QEMU loader smoke PASS**，不是页面渲染、JS、媒体、插件、真实设备或异常路径验证；业务功能 **NOT_TESTED**，实际运行性能和 PSS **NOT_TESTED**。

目标级串行构建墙钟 949.37 s / 948.50 s，但 Baseline 还重建了依赖目标（1,475 步），Candidate 只重编译 common 对象与链接（1,393 步），因此总墙钟不可作为 A/B 性能结论。Ninja 对同一 1,391 个 common 对象的编译耗时和为 885.453 s / 905.765 s（Candidate +20.312 s，+2.29%），单次、不同缓存与主机负载；最终链接记录 35.171 s / 29.683 s，同样只作描述。[逐对象原始数据](rootless/object-compile-durations.csv)、[汇总](rootless/compile-duration-summary.json)。完整包的串行墙钟为 Baseline 1,672.52 s / Candidate 1,819.65 s，构建顺序、缓存与主机负载不同，**不作为 Machine Outliner 的链接或构建性能收益/回退结论**。外层 `/usr/bin/time` 未覆盖命名空间内编译器进程的峰值 RSS，**构建峰值 RSS A/B 为 UNKNOWN**，不使用包装器的 1.8 MiB 数字。

## 状态、停止条件与下一步

| 检查项 | 状态 | 判定范围 |
| --- | --- | --- |
| common 目标与完整 RPM BUILD | PASS | 原 Baseline ELF 完全复现；双方 7 个 RPM 均构建成功 |
| 单变量与 cc1 | PASS | 1,391 条编译命令只增加 `-moutline`；实际产生 helper |
| 目标 ELF 净体积 | PASS | packaged-like ELF 减少 291,072 B |
| 主 RPM 压缩体积 | FAIL | 匹配构建增加 79,904 B；独立 XZ 诊断同方向 |
| 静态 ABI 与安全 | PASS | 导出、依赖、版本、加载权限、RELRO、TEXTREL 检查 |
| EHABI 异常传播 | BLOCKED | 仅有静态覆盖，缺业务异常/回溯入口 |
| QEMU loader smoke | PASS | 有限隔离加载；不代表业务验证 |
| 目标设备性能、内存 | NOT_TESTED | 未连接设备 |
| 全局 Toolchain 推广 | FAIL | 主 RPM 压缩体积负优化，业务及热点性能未知 |

本轮存在明确未压缩代码体积收益，但**主 RPM 净增 79,904 B**，已触发停止扩大实验的条件。保留可复核 Candidate 作为研究证据，**不提交 LLVM Toolchain 默认开启策略，不继续 gRPC，不启动 QuickBuild**。如未来仅针对内存受限且确认常驻的 LWE 进程重新考虑，应先建立业务功能、EHABI 异常/回溯及热点性能测试；新增 **83,376 个 helper 分支/调用点** 与 EHABI 扩张均不能仅凭 loader smoke 排除回退。回滚方式是在目标 CMake 文件移除 `candidate.diff` 的三行 `-moutline` 条件块并重建；原 spec、GBS 配置和工具链均未改动。所有新增文件只在本实验目录；未修改原始 GBS 配置、LLVM 源码、已有实验产物、生产库或设备。完整本地证据哈希见 [EVIDENCE_SHA256.json](EVIDENCE_SHA256.json)。
