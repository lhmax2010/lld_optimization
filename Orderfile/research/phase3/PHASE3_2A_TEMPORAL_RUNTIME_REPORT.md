# Phase 3.2a · ARM32 Temporal Runtime 端到端功能验证

**验收结论为 PASS。** 匹配的 Tizen LLVM 22.1.8 和 Compiler-RT 在隔离 ARMv7l softfp sysroot 中完成了插桩、链接、QEMU user-mode 执行、真实 profraw 写出及 `llvm-profdata merge/show/order` 消费。Phase 2 记录的 ARM32 Runtime 缺口已在这组固定配对的最小功能范围关闭。 [测试结果与工具哈希](evidence/3.2a/run/results.json) · [复验入口](evidence/3.2a/REPLAY.md)

## G0 · 工具和 ABI

- 从保留 ARM SDK 复制所需的用户态目录和工具，另在资源目录提取匹配的 profile archive。原生 ARM Clang 由 `clang-22.1.8-1.6.armv7l` 提供，LLD 和 `llvm-profdata` 由 `llvm-22.1.8-1.6.armv7l` 提供，与 `compiler-rt-22.1.8-1.6.armv7l` 同源包 `llvm-22.1.8-1.6.src.rpm`、同 revision `f999bd406c0a70fe8107aa992164fe6945c5d46a`。SDK 含 glibc 2.40-1.9 和 libgcc 14.2.0-1.9。Compiler-RT RPM 与归档 SHA256 分别为 `1fa2a0fe88ddb5b7ddf48ee9e7d411532bebfef37836dc60e22919a011eb015f` 和 `415c9d161a10e99a61eff50d39cb02f3f531f7eb870b1d52ed3acf4e72c2801e`。 [既有 RPM 回执](../phase2/evidence/2.3/compiler-rt-22.1.8-1.6.armv7l.receipt.txt) · [本轮包身份](evidence/3.2a/run/packages.tsv) · [本轮哈希](evidence/3.2a/run/results.json)
- Clang 显式使用隔离 `--sysroot` 和 `-resource-dir`，目标为 `armv7l-tizen-linux-gnueabi`，开启 Thumb-2、NEON 和 softfp。实际 cc1 argv 包含 Temporal 插桩开关，目标文件含调用 `__llvm_profile_set_timestamp` 的 Thumb 重定位。Clang 展开的链接 argv 选择资源目录下的 `lib/linux/libclang_rt.profile-arm.a`，实际 ARM LLD link map 记录了时间戳和 profraw 写出实现。 [cc1](evidence/3.2a/run/temporal.cc1.txt) · [重定位](evidence/3.2a/run/temporal.relocs.txt) · [展开链接 argv](evidence/3.2a/run/temporal.driver.txt) · [Map](evidence/3.2a/run/temporal.map)
- QEMU 5.2.0 选用 `cortex-a15` user-mode。ELF32 ARM EABI5 产物为 soft-float 调用约定，属性显示 ARMv7/Thumb-2，解释器是 `/lib/ld-linux.so.3`。运行跟踪确认 QEMU 从隔离目录打开解释器、libc 和 libgcc_s。Temporal ELF GNU Build ID `f986999dff7800a80785a019ba76c5906e5510a7` 与四份 Temporal profraw 中的 Binary ID 相同。 [ELF](evidence/3.2a/run/temporal.elf.txt) · [实际加载](evidence/3.2a/run/loader.opens.txt) · [完整命令及回执](evidence/3.2a/run/commands.jsonl)

## 功能和负对照

以 `a`、`b`、`never` 分别表示夹具函数 `phase3_a`、`phase3_b`、`phase3_never`。每个进程正常退出并写独立文件。每份 Temporal raw profile 为 496 字节，普通 PGO raw 为 464 字节。 [夹具源码](evidence/3.2a/temporal_fixture.c) · [原始数据及 JSON](evidence/3.2a/run/)

| 用例 | 调用 oracle | Profile 观察 | 判定 |
| --- | --- | --- | --- |
| A1 / A2 | `a,b,a`，输出 `A:121` | `main → a → b`。小函数的块计数为 `a=2, b=1, never=0`。重复执行的 `a` 只占一个首次访问位置。 | PASS |
| B1 / B2 | `b,a,b`，输出 `B:212` | `main → b → a`。小函数的块计数为 `a=1, b=2, never=0`。重复执行的 `b` 只占一个首次访问位置。 | PASS |
| 保留但未调用 | `never` 保留符号与插桩 | `never` 在链接 Map 中存在，profile 块计数为 0，在 trace 和输出名单中缺席。 | PASS |
| 普通 PGO | 只用 `-fprofile-generate`，输出仍为 `A:121` | 有正常 IR 块计数，`show` 返回 `samples=0 seen=0`。`order` 退出 0 并输出 `# Ordered 0 functions`。 | PASS |
| 缺 Compiler-RT | 同一个 Temporal 对象和同一 ARM LLD，切换至不含 profile archive 的资源目录 | Clang 回落到 target 目录的候选路径，LLD 退出 1，报告 `libclang_rt.profile.a` 不存在，无 ELF。 | PASS |

[原始 A1](evidence/3.2a/run/A1.profraw) · [A1 解码](evidence/3.2a/run/A1.show.txt) · [原始 B1](evidence/3.2a/run/B1.profraw) · [B1 解码](evidence/3.2a/run/B1.show.txt) · [普通 PGO](evidence/3.2a/run/P1.show.txt) · [空名单](evidence/3.2a/run/pgo.order.txt) · [缺库诊断](evidence/3.2a/run/missing.link.txt)

## Merge 与可复现性

固定 LLVM 22.1.8、单线程 merge、reservoir 8、最大 trace 长度 64。用 A1、B1 合并得到 `samples=2 seen=2`，各条 trace 均有 3 个唯一函数。A2 与 A1 的 raw SHA256 相同，B2 与 B1 相同。使用原始输入重复合并和使用新进程输出按相同次序合并时，索引 profile 与 order 文件逐字节相同。在第二个独立输出目录完整重建、再跑及合并，两个 ELF、两个对象、全部 raw profile、索引和 order 的哈希也相同。 [归档索引](evidence/3.2a/run/canonical.profdata) · [合并读出](evidence/3.2a/run/canonical.show.txt) · [重复性回执](evidence/3.2a/run/reproducibility.json)

| 输入次序 | Indexed profile SHA256 | Order |
| --- | --- | --- |
| A1, B1 或 A2, B2 | `7698d8a57bbd5fb794fdd18eec8984e1bb1f208ee795e1046fdda88a3f8c1c99` | `main, phase3_a, phase3_b` |
| B1, A1 | `b2be5313fd754a6261414c8d9dad89e4fe0a71094e9424bd47a738505a19197d` | `main, phase3_a, phase3_b` |

反转输入使保存的 trace 顺序反转，因此索引哈希改变。该夹具的 order SHA256 在两种次序中均为 `6a347e83a89c9f106b27bd7d15ff93d968d10936b5e469a49ba1be2357b447ff`。可复现性验收以固定输入次序为准。 [正向 order](evidence/3.2a/run/canonical.order) · [逆序 trace](evidence/3.2a/run/reverse.show.txt)

## 验收边界

T0 工具与 ABI、T1 插桩链接、T2 真实 profraw 与行为 oracle、T3 同版工具消费全部通过。覆盖范围是一份单线程夹具、已锁定 SDK/RPM 和 QEMU ARMv7-A 用户态。物理 RPi4、真实组件的多线程 trace、插桩与发布符号身份关联、产品性能与 FFmpeg 正式 A/B 仍需独立证据。正式 FFmpeg A/B 维持 HOLD。 [已有准入](PMU_RECOVERY_PLAN.md)
