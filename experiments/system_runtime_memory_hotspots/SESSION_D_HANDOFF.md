# Session D：动态符号与 DSO 依赖候选交接

**DSO 候选 G0 关联已结案。** 29 个旧模型场景在三轮 Idle 中观察到入口、边两端和对象共同映射，全链路哈希匹配为 0。libpsl 保留 `pushd` 实测范围和既有功能门槛，WRT 的 libstdc++ 另有已匹配共载库的同名请求。 [Session D 分析](../dso_lightweight/image_potential/g0/REPORT.md)

**G0 实测交接（2026-12-03）：** [当前 RPi4 Idle 报告](g0/run_20261203_root/REPORT.md)和 [ELF TOP 30](g0/run_20261203_root/elf-hotspots-top30.csv)已发布。`libstdc++` 被 45 个进程映射（PSS 2,549 KiB、代码映射 RSS 各进程合计 42,180 KiB），`libc` 被 54 个进程映射，`libgio` 被 41 个进程映射，`libcrypto.so.3` 被 14 个进程映射（Private Dirty 合计 2,508 KiB）。先核查 `DT_NEEDED`、实际消费者/构造函数/插件入口，再判断 DSO 是否冗余；多进程 Shared Clean/RSS 总和不能当成物理页节省。精确 SHA 匹配的 V8 `.dynsym`/`.dynstr` 为 349,584/1,635,429 B，Visibility 必须先审 ABI、`dlsym` 和符号覆盖。当前设备的 `libcrypto`/`libstdc++` 与旧 Inventory SHA 不同，静态节数据 UNKNOWN。下面的 BLOCKED 描述是权限解除前历史状态。

**G0 2026-12-03 状态：BLOCKED。** 授权 RPi4 `.13` 已连通并确认 headed ARMv7l 镜像，但 `owner` 无权读系统进程 `smaps_rollup`/`maps`。没有新增 DSO 的真实驻留、映射进程数或 Visibility 的设备收益排序，以下候选仍是原静态证据；见[新准入证据](g0/run_20261203/REPORT.md)。

优先核查 gRPC：20261120 镜像 `libgrpc.so.51.0.0` 的 `.dynsym` 398,224 B、`.dynstr` 3,592,789 B，动态重定位 302,928 B；含 15,222 个 R_ARM_ABS32、13,504 个 JUMP_SLOT、2,832 个 GLOB_DAT。动态元数据大，但实际驻留、多个进程共享情况和可隐藏导出比例 UNKNOWN。先分析版本化导出、弱/inline/template 符号、`DT_NEEDED`、消费者 `dlsym`/override 与 ABI；本轮不执行 Bsymbolic 实验。

其次关注 Chromium `libv8.so`（`.dynstr` 1,256,242 B）及 Chromium impl（`.dynstr` 177,954 B、代码规模大）。两个库已在旧镜像使用 RELR，且业务/plugin/JIT 兼容风险高。只有证明某些动态符号/依赖可减少，且真实设备多进程映射与驻留页可测，才值得编译器可见性或链接目标级 A/B。

请以 `top10-candidates.csv` 的路径、包版本与 SHA 对齐，不用不同镜像版本直接比较。任何删除导出或 DSO 依赖的建议必须列出消费者与构造函数/隐式注册风险；动态表文件字节不是 PSS。
