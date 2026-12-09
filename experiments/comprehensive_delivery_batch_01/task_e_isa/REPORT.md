# Task E — ARMv7l hardware divide / ISA baseline

**结论：现有目标镜像中确有整数除法 helper 机会，但只证实了 38 个已提取 ELF 样本中的静态引用；全平台 `-march` 提升继续 BLOCKED，最小支持 SoC 清单 UNKNOWN。** 本轮未改全局 `-march`、`-mfloat-abi`、RPM 或镜像。

`audit_divide_helpers.py` 对 Baseline 1247737 已保存的 38 个样本逐一比对其镜像 inventory SHA-256，再读取动态未定义符号。8 个样本含 `__aeabi_idiv`/`__aeabi_idivmod`：LWE common-impl、Chromium EWK/ubrowser、TFLite、TTS `libsmt` 及三个 gRPC 库。逐文件结果见 `divide-helper-samples.csv`。这只是**动态符号存在性**，不是调用次数、CPU 热点、执行耗时或全镜像覆盖；静态归档中的 helper 和内联除法不在该统计内。

使用同一 LLVM 22.1.8 `llc` 对固定两函数 IR (`divide.ll`) 做最小代码生成对比：`thumbv7`/Cortex-A9 基线为 `b __aeabi_uidiv`、`b __aeabi_idiv`；只加 `+hwdiv` 后为 `udiv`、`sdiv`，见 `divide-armv7a.s` 和 `divide-hwdiv.s`。这证明工具链可在启用相应指令特性时消除 helper 调用，**不证明任何产品 CPU 都支持该指令，也不证明实际包收益**。`-mtune` 只改变调度/成本模型，不能代替 ISA 可用性合同；ARMv7-A、ARMv7VE 或 ARMv8 AArch32 的硬件除法保证边界须按产品支持集合核对。

下一步先由产品 owner 提供每个设备/SoC、最低 CPU core、AArch32 Thumb/ARM 状态与第三方应用 ABI 的完整清单。若全部支持，可选择一个已有性能热点包在同源同依赖下比较硬件除法单变量，固定 `softfp`、NEON、其他优化及目标设备；记录代码、helper 绑定、真实 CPU、异常/安全和低端 SoC 启动。若任何受支持 CPU 缺少硬件除法，则停止全平台 ISA baseline 提升，只考虑明确设备限定的包或 CPU dispatch。不能从本轮样本估算收益百分比。
