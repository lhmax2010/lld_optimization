# I‑2 · 主线移植只读核对

检查对象是 06 和 07 对 LLVM main `3acf22533a7a15b46e50497da72d27ef2c868ff4` 的保存补丁及锁定的本地源码。主线补丁和构建树均保持原样。

| 对象 | ARM exidx 起始检查 | 窄化检查 |
|---|---|---|
| 06 单独使用 | 只检查第一条 `R_ARM_PREL31` 指向同一输入节。缺代码符号值和隐式 addend 的零值检查。 | 尚未引入 extab 重定位签名。 |
| 06 → 07 | 07 添加代码入口的隐式 PREL31 addend 零值检查，仍缺同一分支中代码符号的 `d->value == 0` 检查。07 对 extab 引用中的目标符号另有零值检查。 | `ExtabReloc::offset` 为 `uint32_t`，聚合初始化仍直接传入 `rel.r_offset`。固定主线源码的 `ELFTypes.h` 中，ELF64 的 `ELFT::Addr` 封装 64 位整数，因此仍存在同一处 Clang 窄化问题。 |

06 的代码入口条件见 [06 补丁第 87 行](../../patches/06-ehabi-icf-correctness-llvm-main.patch#L87)。07 的两个入口分支和聚合初始化分别见 [07 补丁第 61 行](../../patches/07-ehabi-icf-v2-llvm-main.patch#L61) 与 [第 91 行](../../patches/07-ehabi-icf-v2-llvm-main.patch#L91)。此前主线 `check-lld` 的 0 失败结果来自使用 GCC 的本地构建。本轮采用源码核对，没有重新编译主线。[此前主线报告](../ehabi_icf_upstream_check_2026_12_11/REPORT.md)
