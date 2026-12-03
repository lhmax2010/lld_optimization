# 最小单变量 A/B 方案

当前只设计实验，没有执行包构建、镜像构建、QuickBuild 或设备测试。实验前先冻结同一源码 RPM、补丁、GBS profile、依赖 RPM 哈希、Clang/LLD 二进制、优化等级、GC/ICF/RELR 状态、strip/debug 策略及并行度。Baseline 与 Candidate 分离构建根；候选唯一源差异是指定 CMake 目标的编译选项 `-moutline`。不加 `-Oz`、LTO、`-enable-linkonceodr-outlining` 或 linker 优化选项。

1. **优先：LWE common 主引擎。** 复用 `experiments/relr_expansion/lwe/` 已验证的 SRPM、441 个依赖内容身份、GBS 隔离方式和串行 Ninja 调度。对 `build/starfish.cmake` 中的 `starfish.shared_library`，仅在 `TARGETNAME STREQUAL "lightweight-web-engine.common"` 时追加编译选项 `-moutline`，不要追加到链接选项或 TV/静态库目标。准确确定 CMake 实际目标编译命令和其全部源文件；若 static library 对主 DSO 提供代码，必须先明确同一源文件是否由 shared/static 两侧复用，避免改变对照目标。保持双方已有 `-Os`、`-fno-lto` 等有效选项一致。
2. **次选：gRPC `grpc` 目标。** 已有 ARMv7l 成功日志明确 CMake `Built target grpc`、输出 `libgrpc.so`，对应发布样本 `.text` 3,419,268 B。先取得与该日志同源的 `grpc-1.76.0-0` SRPM、依赖内容及最终编译命令；这些输入未像 LWE 一样建立可重复的本地 Baseline。仅在这些前提满足后，对 CMake `grpc` 目标加 `-moutline`，其余 22 个 ELF 不变。若无法锁定输入或原构建命令，停止 gRPC 实验并标记 BLOCKED。

每个组件的证据及比较：

- 保存 `git diff`/源码归档 diff、完整编译与链接 argv（含响应文件）、实际 Clang/LLD 路径和 SHA-256、依赖 RPM 清单与 SHA-256、所有目标 `.o` 哈希、未 strip/已 strip ELF、主 RPM、构建日志及 `/usr/bin/time -v` 的墙钟和最大 RSS。先确认 Candidate 的 **实际 cc1** 含 `-enable-machine-outliner`，而 Baseline 不含；若发生 LTO，同时确认 link plugin 的参数。若未传递或没有产生 `OUTLINED_FUNCTION_*`/优化记录，先检查是否本就无可提取序列，不能虚报收益。
- 用 `readelf -SW -l -d -Ws -V -r -u`、`llvm-objdump -dr --no-show-raw-insn`、link map 及 RPM 解包对比 `.text`、`.ARM.exidx/.ARM.extab`、其他 alloc 节、PT_LOAD、ELF/RPM 总字节、导出符号、SONAME、DT_NEEDED、版本需求、GNU_RELRO、GNU_STACK、W^X、TEXTREL。按可配对目标统计新增 outlined 函数和调用点。记录 `-fsave-optimization-record` 或 `-Rpass=machine-outliner` 能否实际产出明细；以产物反汇编复核，不能只信 flag。
- 构建时间须让双方使用同等缓存状态和并行度；峰值 RSS 指编译/链接过程，不冒充运行时 PSS。若 ELF 减小而 RPM 不减小，记录压缩差异；代码节字节不直接等于页或系统内存收益。静态 ABI/安全通过后才安排已有隔离 QEMU 最小加载；正式业务、异常、回溯及性能需要后续授权的目标设备窗口。

**停止条件：** 源码/依赖/工具身份不同；Baseline 无法复现；Candidate 改变了优化等级、GC/ICF/RELR/LTO 状态或其它目标；`-moutline` 被忽略；构建、链接或 `%check` 新失败；SONAME/导出 ABI/安全属性非预期变化；ARM EHABI 回溯、异常展开或功能回归；冷/热加载与热点调用出现不可接受回退。若 `.text` 没有可确认节省且 RPM 也没有改善，停止向其它包扩展。任何 UNKNOWN 保留 UNKNOWN，不制造体积或内存收益。
