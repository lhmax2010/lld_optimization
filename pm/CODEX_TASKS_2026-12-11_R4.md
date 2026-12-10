# Codex 任务书 R4（2026-12-11）

背景：R3 已审核（见 PM_HANDOVER "PM 审核记录 R3"）。板子仍不可用，RT2 继续暂停。

通用约束与 R3 相同：不连接设备，不刷机，不启动 QuickBuild，不提交 Gerrit 或上游；不使用 `-Oz`、MLGO、Orderfile；重型构建放在 NVMe 上；公开仓库不写设备地址、内部主机路径、凭据或内部源码；每个任务单独写报告，写明 PASS/PARTIAL/FAIL/BLOCKED 和证据等级；每完成一个任务就提交并推送一次；不修改 HQ 汇报和矩阵。

## A 组：离线，可以直接执行

### H1（P0，约 3 小时）EHABI ICF v2 加固

1. 在 v2 本地 LLD 上运行完整 `check-lld`，与同一源码不打 v2 补丁的结果对比，失败项逐一说明原因。
2. 补充 ARM lit 负例，每例都要求 **不折叠**：
   - extab 字节相同，但 typeinfo（R_ARM_TARGET2）目标不同；
   - extab 字节相同，但 personality 不同；
   - LSDA 内容不同；
   - extab 不在所在节的 0 偏移处；
   - 使用 RELA 形式的重定位。
3. ARM 异常运行测试，用 qemu-arm 用户态加已保存的目标 loader 和 libc：
   - 写一组小型 C++ 测试，包括：代码相同但 catch 类型不同的函数、代码与异常处理都相同的函数、通过 C 回调抛出的异常、`std::terminate` 路径、`pthread_cancel` 强制 unwind；
   - 用本地 Tizen Clang 编译，分别用原版 LLD、修复版和 v2 链接，均加 `--icf=safe`；
   - 对比三者的折叠情况和运行输出。期望结果：原版至少能复现一处异常处理错误（作为阳性对照），修复版和 v2 全部正确。
   - 不要使用任何内部源码。

输出：`experiments/ehabi_icf_v2_2026_12_11/HARDENING.md`，附 lit 补丁、测试源码和结果 CSV。

## B 组：需要用户在场完成 GBS 认证，未经用户明确通知不得执行

- G1：GStreamer 单包 A/B。只在 `libgstreamer-1.0` 的 C 代码上去掉 `-fexceptions`。比较 exidx/extab、ELF、RPM、ABI，并在 QEMU 中跑 backtrace 和错误路径的冒烟测试。
- G2：在 spec 中实现共享 helper 的末尾注入方式（O1 的包级实现），并验证 157/157 个 ELF 的 `DT_NEEDED` 顺序不变。
