# ARMv7l RPi4 PMU 根因调查

## 结论

当前镜像的启动内核缺少 Cortex-A72 对应的 ARM PMUv3 驱动。运行中的设备树提供了 A72 PMU 节点、四个中断和 CPU 亲和关系，但没有匹配的 `armv8-pmu` 平台驱动，也没有 `armv8_cortex_a72` perf 事件源。启动内核与公开 LLVM 镜像的 `zImage` Build ID 一致。同一快照的开发 RPM 配置将 `CONFIG_ARM_PMUV3` 留为未启用，启动载荷及实机检查均支持这一归因。正式 FFmpeg A/B 维持 **HOLD**。 [L3.1 原始探针](evidence/l3.1/pmu-probe.stdout.txt) · [恢复计划](PMU_RECOVERY_PLAN.md)

## 当前内核及证据等级

**实测**指在指定 RPi4 上直接读取或复用既有设备探针。**实物**指核验保留或公开产物。**源码**指固定版本的实现。**推导**说明归因过程。缺失证据标为 **UNKNOWN**。本轮板端操作限于普通会话只读查询，既有 L3.1 探针未重跑。

| 检查 | 证据 | 判定 |
| --- | --- | --- |
| 内核、ABI、编译器 | **实测＋实物。** ARMv7l，`6.12.80-arm-rpi4-v7l`，快照 `tizen-unified-toolchain_20261127.023012`。`/proc/version` 为 Clang/LLD 22.1.8，内核时间戳为 2026-11-27 03:41:01 UTC。`/sys/kernel/notes` 的 GNU Build ID `9c25789ef3fed5e6681519add5507236bb50d1c3` 与公开 RPM 的 `zImage` 内核载荷和编译横幅匹配。 | 当前启动内核可追溯到公开快照。 |
| 编译配置 | **实物。** 同快照普通 ARMv7l 开发 RPM 的 `boot/kernel/devel/kernel-devel-arm-rpi4/.config` 第 7、12–13 行为 Clang/LLD 22.1.8，第 262、397、500、5955–5956 行分别启用 `PERF_EVENTS`、`CPU_V7`、`HW_PERF_EVENTS`、`ARM_PMU` 和 `ARM_V7_PMU`。第 5957 行为 `# CONFIG_ARM_PMUV3 is not set`。 | 实机无可读的运行内核配置副本。开发 RPM 配置是同快照伴随证据。 |
| 驱动和事件源 | **实测＋实物。** `/sys/bus/platform/devices/pmu` 存在，无 `driver` 链接；平台驱动列表有 `armv7-pmu`，无 `armv8-pmu`。`/proc/kallsyms` 有 ARMv7 和公共 PMU 符号，无所查 ARMv8 PMU 符号。`zImage` 解压载荷有以 NUL 结尾的 `armv7-pmu`，无 `armv8-pmu` 或 `armv8_cortex_a72`。事件源只有 `breakpoint`、`kprobe`、`software`、`tracepoint` 和 `uprobe`。 | 启动内核缺少 A72 对应驱动。 |
| 设备树和 IRQ | **实测＋实物。** 运行树 `/pmu` 的 `compatible` 为 `arm,cortex-a72-pmu`，无 `status`，由根节点继承 `interrupt-parent=1`，指向 GIC-400。四个三单元 IRQ 描述为 `<0 16 4>` 至 `<0 19 4>`（SPI、高电平触发）。亲和 phandle `0x39–0x3c` 与 CPU 0–3 对应。上述属性匹配公开 RPM 的 DTB。`/proc/interrupts` 无 PMU action。 | DT 已描述符合驱动匹配的 PMU。IRQ 是否实际送达为 UNKNOWN。 |
| 启动日志 | **实测。** 普通会话可读 `dmesg`，有 GIC 初始化记录。当前日志缓冲区中 `hw perfevents`、`armv8-pmu`、`CPU PMU` 匹配数为 0。 | 与驱动缺失一致。日志本身并不能证明驱动未编入。 |
| perf 权限 | **实测。** `perf_event_paranoid=2`，普通会话没有 `CAP_PERFMON`。既有同设备直接 `perf_event_open` 探针可打开当前进程的 `task-clock:u`、`minor-faults:u`、`major-faults:u`。用户态 `cycles:u`、`instructions:u`、L1I/iTLB miss 均返回 `ENOENT`。 | 失败发生在内核事件打开路径。其他作用域的权限仍须按下一轮测量方式核验。 [探针](evidence/l3.1/pmu-probe.stdout.txt) |

### 产物身份与复验

当前两个 RPM 均为 ARMv7l `6.12.80-0`，源包 `rpi4-linux-kernel-6.12.80-0.src.rpm`，VCS `platform/kernel/linux-rpi@42aeefac58edeb081aff440f0b60be71cbe49755`。首先以官方 `repomd.xml` 校验 primary 元数据，再用 primary 中的 SHA256 校验 RPM，RPM 载荷摘要亦通过。 [快照元数据](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261127.023012/repos/standard/packages/repodata/repomd.xml) · [内核 RPM](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261127.023012/repos/standard/packages/armv7l/arm-rpi4-linux-kernel-6.12.80-0.armv7l.rpm) · [开发 RPM](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261127.023012/repos/standard/packages/armv7l/arm-rpi4-linux-kernel-devel-6.12.80-0.armv7l.rpm)

| 产物 | SHA256 |
| --- | --- |
| 内核 RPM | `77187af06b689c74fce5cec6f901c581975414ed98acd562cff55ef339a11420` |
| 开发 RPM | `eaefd0009d8c11de82c195c7bd0a1a30398ea8386e3373cc7712d3ecee7cfdc4` |
| `/boot/zImage` | `04284be20572863115ab7145eb061eb680504c9120179ea66545c35b38b043aa` |
| `zImage` 解压的启动载荷 | `42f39dbb8066ccb4a4aead0f2a3e7585c7ff6af835cbca140783956818b84a06` |
| `/boot/bcm2711-rpi-4-b.dtb` | `a0561668ec520b0605cdc8b7be6844365ce44f569f363e85f3d7332e1989d6ed` |
| 开发 RPM 内 `.config` | `688e66c3d0c2e31c09fb563d9905420475319787c4d6764cd7b7e210a4f6d33c` |

可用 `rpm2cpio` 提取上述文件。从 `zImage` 十进制偏移 33353 读取 gzip 流，在解压载荷偏移 28707312 检查 `namesz=4`、`descsz=20`、`type=3` 的小端 GNU note。载荷还有一条 GNU note，必须用实机的类型和 Build ID 比对。开发包的 `vmlinux` GNU Build ID 为 `a3e3ac9ac487ab255e1faad0b885ef873916131b`，与实机不同。启动载荷没有 `IKCFG_ST` 标记，`/proc/config.gz` 缺失，因此运行内核的完整配置字节仍为 UNKNOWN。当前只校验了实机树的相关属性，普通会话未能读取完整启动 FDT，其全量 SHA256 为 UNKNOWN。

### 源码因果链

1. 在锁定的 Tizen 内核 revision 中，非 RT ARM 入口用 `tizen_bcm2711_defconfig`，spec 使用 `merge_config.sh` 和 `olddefconfig` 生成最终配置。当前 ARM32 defconfig 未指定 `CONFIG_ARM_PMUV3`。该 Kconfig 依赖 `HW_PERF_EVENTS && ((ARM && CPU_V7) || ARM64)`，默认值仅由 `ARM64` 打开。编译器的选择不在这个默认值表达式内。 [Tizen spec 第 4–5、187–201 行](https://review.tizen.org/gerrit/gitweb?p=platform/kernel/linux-rpi.git;a=blob;f=packaging/linux-rpi.spec;hb=42aeefac58edeb081aff440f0b60be71cbe49755) · [内核 Kconfig 第 146–153 行](https://review.tizen.org/gerrit/gitweb?p=platform/kernel/linux-rpi.git;a=blob;f=drivers/perf/Kconfig;hb=42aeefac58edeb081aff440f0b60be71cbe49755#l146)
2. `drivers/perf/Makefile:9` 只在 `CONFIG_ARM_PMUV3` 开启时加入 `arm_pmuv3.o`。该驱动的 OF 表含 A72，启动时注册 `armv8-pmu`。ARMv7 驱动的 OF 表无 A72 条目，无法接管此节点。 [Makefile 第 9–11 行](https://review.tizen.org/gerrit/gitweb?p=platform/kernel/linux-rpi.git;a=blob;f=drivers/perf/Makefile;hb=42aeefac58edeb081aff440f0b60be71cbe49755#l9) · [PMUv3 第 1376–1443 行](https://review.tizen.org/gerrit/gitweb?p=platform/kernel/linux-rpi.git;a=blob;f=drivers/perf/arm_pmuv3.c;hb=42aeefac58edeb081aff440f0b60be71cbe49755#l1376) · [ARMv7 第 1948–1954 行](https://review.tizen.org/gerrit/gitweb?p=platform/kernel/linux-rpi.git;a=blob;f=drivers/perf/arm_v7_pmu.c;hb=42aeefac58edeb081aff440f0b60be71cbe49755#l1948)
3. 驱动匹配后，平台 probe 才能解析并申请 IRQ，随后注册 CPU PMU。本机缺失发生在这条路径之前。现有证据无需修改 DTB 或放宽 perf 权限即可解释 `ENOENT`，实际 IRQ 计数要等驱动恢复后核实。 [设备树第 435–442 行](https://review.tizen.org/gerrit/gitweb?p=platform/kernel/linux-rpi.git;a=blob;f=arch/arm/boot/dts/broadcom/bcm2711.dtsi;hb=42aeefac58edeb081aff440f0b60be71cbe49755#l435) · [平台 probe 第 156–171、190–232 行](https://review.tizen.org/gerrit/gitweb?p=platform/kernel/linux-rpi.git;a=blob;f=drivers/perf/arm_pmu_platform.c;hb=42aeefac58edeb081aff440f0b60be71cbe49755#l190)

## GCC 与 LLVM 历史对照

| 对照 | 内核身份、配置与补丁 | DTB 和 PMU 证据 |
| --- | --- | --- |
| 历史实机正例 · `20261028.105834` | **既有实测。** ARMv7l `6.12.80-arm-rpi4-v7l`，GNU Build ID `d9c293aaae06e2f3b9a2136fed98e6f1677d5312`。保留记录有镜像与启动日期，未锁定启动内核的编译器、源码 revision 或完整 `.config`。公开旧快照未能重新取得。 | A72 设备绑定 `armv8-pmu`，事件源 `armv8_cortex_a72`，启动日志登记 7 个计数器。直接硬件 cycles 与 instructions 均非零，cycles 采样有 type=0/config=0 的真实 IP 记录。该次启动的原始 DTB SHA256 为 UNKNOWN。 |
| 历史实机正例 · `20261104.160709` | **既有实测。** 同 ABI、同 kernel release，GNU Build ID `395733b9c917cb98309b39cc3ec379c03ac36b3f`。旧快照的精确内核 RPM、配置及源码 revision 为 UNKNOWN。 | 已有硬件 cycles 采样记录，type=0/config=0。该次启动的 DTB SHA256 与 IRQ 计数为 UNKNOWN。 |
| 可确认 GCC/BFD 的历史开发 RPM · `20261120.082616` | **实物。** GCC 14.2.0 / GNU ld 2.43，普通 RPi4、相同 kernel release，相同源码 revision `42aeefac58edeb081aff440f0b60be71cbe49755`。保留 `.config` 的第 5958–5960 行启用 `ARM_PMU` 和 `ARM_V7_PMU`，未启用 `ARM_PMUV3`。配置 SHA256 `04bc96c3d6a5d1e919136044cfd5028ab74e61c39b89893c82c3b694124b6ef3`。 | 此证据来自开发包，未与硬件 PMU 正例绑定。同快照的启动 RPM 本轮返回 HTTP 404，保留发布元数据中有其摘要，DTB 和启动载荷未取得。 [GCC 快照](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261120.082616/) |
| 早期 LLVM 发布构建与单开关构建 | **实物。** 保留的 `20261022.054557` 基线与本地补丁构建均为 Clang/LLD 22.1.8。补丁基于内核 revision `21645b17c0d913e2ba7e10fbc9c993d286b3f57d`，只给普通 ARMv7l defconfig 加 `CONFIG_ARM_PMUV3=y`。两份生成配置各 5649 项，唯一差异为该开关。 | 两个内核 RPM 的 `bcm2711-rpi-4-b.dtb` 与当前 RPM 三者 SHA256 相同。基线载荷缺少两个 A72 驱动标识，打开开关后两者均出现。此补丁产物没有与上述实机正例绑定。 |

历史正例来自保留的 PMU 设备检查、计数和样本归档。对照说明同类 ARMv7l RPi4 能提供硬件 PMU，且在同一 LLVM 工具链下单开关即可改变 A72 驱动是否进入启动载荷。用户提到的 **GCC 正例**目前缺少能将 GCC 启动横幅或精确启动包和非零 cycles/instructions 绑在一起的收据，GCC 正例的补丁与 DTB 差异保留 **UNKNOWN**。如需闭合这一项，应取得同一次启动的 GNU Build ID、完整启动包/DTB 哈希和计数收据。这项缺口不阻塞当前内核缺驱动的诊断。

本轮未改动 Kernel、DTB 或系统配置，未刷机、部署 FFmpeg 或执行正式 A/B。
