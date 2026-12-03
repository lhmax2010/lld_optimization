# 全镜像 DSO 裁剪潜力 · G0 关联与结案

2026-12-03 · RPi4 headed ARMv7l · G0 源提交 `51b09bc`

**G0 缩小了优先排查范围。** 三个旧镜像共有 257 个相同的「单边、可执行入口、退出对象集合」场景，涉及 100 条边。三轮现有 Idle 快照中，29 个场景的入口、候选边两端及预计退出对象共同出现，覆盖 16 条边、21 个不同入口。**0 个场景的入口、边两端和预计退出对象全部通过设备路径哈希核对。** 现有设备数据提供了消费者和内存成本，裁剪收益仍待对应版本和业务条件验证。 [静态全镜像报告](../REPORT.md) · [G0 采集报告](../../../system_runtime_memory_hotspots/g0/run_20261203_root/REPORT.md) · [关联摘要](summary.json)

## 库的实测成本与可裁剪性

下表为三次相同 Idle 工作负载快照。映射数为逐轮去重进程数，PSS 和 Private Dirty 为每轮按 VMA 汇总后的三轮中位数。

| 设备映射路径 | 进程数，每轮 | PSS KiB | Private Dirty KiB | 现有删边证据 |
| --- | ---: | ---: | ---: | --- |
| `libstdc++.so.6.0.33` | 45 | 2,549 | 1,180 | 旧图两个退出场景。Idle 中只有 `wrt-loader` 一项共同映射，另有已核对的同名依赖请求 |
| `libcrypto.so.3` | 14 | 4,742 | 2,508 | 旧库作为 owner 有九个退出场景，拟退出的是 `libpthread.so.0`，九个入口在本次 Idle 均未出现 |
| `libgio-2.0.so.0.8000.5` | 41 | 1,226 | 896 | 既有候选的可执行入口闭包中没有本库的退出场景 |

三者的设备文件 SHA-256 均与旧 Inventory 对应路径不一致。表中使用设备采样的映射事实。其当前 `DT_NEEDED`、符号、节和重定位属性均未由旧文件推定。消费者是实际映射进程，例如三个库都出现于 homescreen `runner`、`enlightenment`、`wrt-loader` 和 `pushd`。向下查找时需要区分同一进程里有哪些 ELF 发出了直接依赖请求。 [重点库按轮指标及哈希](focus-hotspots.tsv) · [逐消费者指标](focus-consumers.tsv)

## 由 G0 调整的优先级

1. **libpsl 继续保留。** 三轮均在一个 `pushd` 进程中看到 libpsl 和两项 ICU 共享库。ICU uc 在该进程内的 PSS/Private Dirty 为 **86/44 KiB**，ICU data 为 **8/8 KiB**，合计 **94/52 KiB**。ICU uc 文件路径哈希匹配，`pushd`、libpsl 和 ICU data 的路径哈希缺失。Idle 未出现 `curl` 等另外四个旧入口。此前 `curl` 的隔离 ARM A/B 仍是实际退出四个对象的证据。推广门槛继续覆盖 `RTLD_LOCAL` 后加载 C++ 模块时的异常传播、线程取消、清理和三个 `__cxa_*` 弱符号的绑定。 [按入口和对象的观测](idle-observed.tsv) · [设备验收门槛](../../DEVICE_VALIDATION.md)
2. **libacl → libattr 有最宽的普通候选覆盖，维持待验证。** 旧图覆盖 131 个入口。本次有 14 个对应入口共 17 个实际进程共同映射，包含两个 `systemd` 实例及 `systemd-journald`、`systemd-udevd` 等。其中 libattr 的实测 PSS/Private Dirty 为 **114/108 KiB**。libattr 全部 19 个映射进程的对应值为 **130/124 KiB**。libacl、libattr 设备哈希缺失，部分宿主哈希不匹配。旧图同名异版本导入、初始化及动态查找风险仍需复核。
3. **下调 WRT 的 libstdc++ 删边优先级。** `wrt-loader` 进程内的 libstdc++ 映射成本为 **60/28 KiB**。同一进程里，`libchromium-impl.so`、`libnode.so`、`libv8.so`、ICU i18n 和 ICU uc 这五个共映射文件均与旧 Inventory 精确匹配，且各自的 `DT_NEEDED` 都请求 `libstdc++.so.6`。这些请求提供了独立的保留路径线索。原先只考察启动闭包中的一条直接边，会遗漏当前 WRT 业务中其他已装载库的依赖。
4. **libcrypto 和 libgio 作为成本热点保留。** 现有边账本没有证据表明能让这两个库退出上述 Idle 消费者。兼容存根类有 10 个旧场景在本次 Idle 共同映射，沿用兼容性保护。Bluetooth 待设备验收，TFLite 维持停止。 [按历史单边聚合的观测](edge-exposure.tsv)

## 统计口径

三轮有效进程为 52、52、54 个。使用 `snapshot + PID + starttime` 关联 G0 的 `exe` 和 VMA，以旧入口、owner、目标及预计退出对象的精确路径筛选同进程共映射。每条边按去重进程计数。PSS 与 Private Dirty 按观测 VMA 求和，同一候选内区分多个退出对象。各边可能涉及同一 VMA，跨边不相加。共映射不能确认是哪条边触发装载，观测 PSS 也不能直接换算成删边后的节省。

哈希按 G0 取得的设备路径文件比对。共映射文件只有路径与字节哈希同时匹配，才使用该文件的旧 Inventory 属性。可用哈希只覆盖 G0 选取的一部分路径。文件身份比对不能替代整组依赖身份验证或装载时绑定证据。重新读取原始快照并复核了原三轮采集的进程数、文件 VMA 数和进程内存汇总。 [输入、重放脚本和本地清单](REPLAY.md)

**研究阶段结束。** 已交付从旧镜像闭包到真实消费者的只读筛查。CI 可先记录实际链接 argv、目标 ELF SHA-256 和依赖闭包，再把有独立加载对象收益的候选与 G0 进程映射关联。现有证据支持保留 libpsl 进入既定设备验收。其余 Idle 热点的成本用于排序，候选的功能、ABI 和内存收益以匹配版本的验证为准。
