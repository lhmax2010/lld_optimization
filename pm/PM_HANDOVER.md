# LLVM/LLD 轻量化研发交接

更新时间：2026-12-09（America/Los_Angeles）。目标产品是 TV Tizen；当前构建、镜像与运行验证平台是 **RPi4 Tizen headed ARMv7l**。TV 产品尚未完成 LLD 适配。所有现有量化收益只适用于各自的 RPi4 或受控 RPM 实验，不能记为 TV 产品收益。内部 TV 源码、配置、设备记录和二进制不在本仓库发布。

## 已完成且保留的成果

| 方向 | 已验证事实 | 适用范围与交付状态 | 证据 |
|---|---|---|---|
| Guarded RELR | RPi4 实验镜像新增 1,329 个 RELR ELF；配对 ELF 合计 −6,783,840 B、动态重定位表 −6,918,456 B。镜像下载包 +117,941 B，存在 Base 输入漂移，不可归因为严格单变量镜像收益。 | 旧实验镜像与局部真机数据有效；正式 `tizen_base` 移植的本地 LLD 回归 2,557 项通过，尚未正式合入。 | [阶段报告](../experiments/tv_optimization_delivery_2026_12_09/REPORT.md)、[交付矩阵](../experiments/comprehensive_delivery_batch_01/DELIVERY_MATRIX.md) |
| Safe ICF | 旧 RPi4 镜像 `.text` 合计 −2,613,884 B；下载包 +459,867 B。 | 旧收益先于 ARM EHABI 正确性修复；修复版镜像收益仍 UNKNOWN。独立正确性补丁本地 check-lld 2,559 项通过，尚未正式合入。 | [阶段报告](../experiments/tv_optimization_delivery_2026_12_09/REPORT.md)、[交付矩阵](../experiments/comprehensive_delivery_batch_01/DELIVERY_MATRIX.md) |
| ThinLTO | GStreamer 1.24.11 的官方快照 GBS A/B 匹配 409/409 构建依赖 NEVR，实际 backend 生效；157 个配对 ELF 合计 −107,556 B，主 RPM +3,304 B，出现一项弱导出变化。 | 默认关闭的平台适配为必须继续的任务；已有 A/B 不重建，严格 ABI 尚待 owner 判断。 | [GStreamer A/B](../experiments/thinlto_gstreamer_product/REPORT.md)、[输入状态](../experiments/tv_optimization_delivery_2026_12_09/TV_INPUT_STATUS.md) |
| 其他技术 | Machine Outliner、Balanced Partitioning、Visibility 等历史机制与包级证据保留。 | 不能把旧组件结果当作 TV 产品或当前代表性组件收益。 | [15 项技术矩阵](../experiments/tv_optimization_delivery_2026_12_09/TECH_MATRIX_15.md) |

## 最新决策和当前任务

1. 以 RPi4 Baseline QuickBuild 1247737、Unified `20261203.094314`、Base `20261203.022926` 为当前匹配输入。代表组件优先为 Dali3 adaptor、GStreamer、Chromium、CoreCLR 和 RPi4 Kernel 6.12.80；TV 使用相应组件家族但版本可能不同。LWE、Bluetooth、EFL 不作为主要产品代表。
2. Dali3 官方 SRPM/spec 已校验；原有 `-Os`、function/data sections、GC、`--as-needed` 和局部 visibility 已保留。**GBS Baseline 已构建成功**，459 个依赖 NEVRA、实际 Clang/LLD 路径和二进制哈希已固定；主 RPM 911,608 B，核心 ELF 2,205,408 B，见[Baseline 报告](../experiments/dali3_multiopt_2026_12_09/REPORT.md)。ThinLTO、Machine Outliner、Oz 三个独立 Candidate 待完整 RPM 构建；新系统认证弹窗未完成，构建入口 BLOCKED，未发生 Candidate 编译。原先的 Visibility 差分已被实际 argv 排除：454/454 项目编译已有 `-fvisibility=hidden`，见[预检](../experiments/dali3_multiopt_2026_12_09/VISIBILITY_PRECHECK.md)。Outliner 和 Oz 的单对象实验有真实数据但不能替代包级结果。原始 RPM、构建根及完整日志只留当前 workspace，不推送公开 GitHub。
3. RPi4 Kernel 源码、spec、`.config`、`zImage` 和 `Module.symvers` 已由匹配快照 SRPM/RPM 固定。该 ARM32 源码未选择 Clang LTO 所需的 Kconfig 架构能力，Kernel ThinLTO 为 BLOCKED，不强行加旗标。基于原 spec 的 DCE 和 Size 独立 Kconfig 差分及[高容量机器构建入口](../experiments/rpi4_kernel_dce_size/build_on_machine.sh)已生成；脚本仅过语法和输入门禁，实际构建、linker script/KMI/启动门禁均 NOT_TESTED。
4. GStreamer 不重复 ThinLTO A/B。一次使用真实 Core 链接输入的 `--exclude-libs=ALL` 单变量重链已完成：Baseline replay 与原 ELF SHA 完全一致，Candidate 也字节一致，体积/动态符号收益为 0，故该 Core 链接不推广此选项。RPM 和运行时未测。见[重链报告](../experiments/gstreamer_visibility_relink/REPORT.md)。
5. GStreamer Core 的一个真实 Thumb-2 对象做了硬件除法单变量重放：代码节 −118 B，32 位除法 helper 重定位 39→0。Dali3 一个真实 C++ 对象启用 Machine Outliner 后代码节 −1,300 B、EHABI +720 B、分配节合计 −344 B、产生 180 个 helper 和 370 个代码引用；同对象只将最后 `-Os` 改为 `-Oz` 时，代码节 −52,182 B、分配节合计 −50,544 B、EHABI +4,984 B。这些是对象级证据，未验证 CPU ISA、最终链接、ABI、异常语义或运行收益；不能全局启用。见[硬件除法](../experiments/gstreamer_hwdiv_object/REPORT.md)、[Outliner](../experiments/dali3_multiopt_2026_12_09/OBJECT_OUTLINER_REPORT.md)与[Oz](../experiments/dali3_multiopt_2026_12_09/OBJECT_OZ_REPORT.md)。GFM 和 Compiler-RT/Libunwind 保持既有停止条件。
6. RELR 正式分支评审与 Safe ICF EHABI 正确性评审独立推进，未获评审/产品授权前不全局启用。

## 阻塞与准入

- 当前工作机 30 GiB RAM，2026-12-09 构建前约 18 GiB available，4 GiB swap 基本占满；GBS 设 `--threads=1`、Dali spec `jobs=2`。大型 Kernel、Chromium、CoreCLR 构建转交有资源预算的内网机器；不要求当前主机 SSH 控制。
- Dali3 Candidate 需要新的图形化管理员认证以重用隔离 GBS 根。两次认证请求均未完成；待认证进程已精确终止，Baseline 不受影响。下次认证后使用已准备的单会话顺序构建，不重复 Baseline。
- 高性能机器仍需实际工作路径、可访问的已匹配 Base/Unified 仓库、Clang/LLD 二进制哈希及构建资源限额。可执行的 RPi4 Guide 在 [构建目录](../build_guides/tv_optimization/README.md)；合成脚本自测不算实际构建。
- Dali/Kernel 的 ABI、EHABI、功能、安全、模块及运行时门禁分别执行。没有真机数据的静态体积变化不得写成 PSS 或性能收益。本轮不连接设备、不刷机、不启动 QuickBuild。

## 下一步与证据索引

1. 复用已完成的 Dali3 GBS Baseline，逐一完成独立 Candidate，固定各侧最终编译/链接 argv、依赖身份及 ABI/安全差异，并在每个量化结果完成时提交报告。
2. 对 Kernel DCE/Size 先核实原 spec/配置下的单变量注入和构建容量，再执行 Baseline/Candidate；保持正常与 RT 目标、模块配置及 KMI 门禁一致。
3. 根据 GStreamer 原有对象和响应文件筛选可重链的新技术；对 Hardware Divide、GFM、Compiler-RT/Libunwind 保持既有证据与停止条件，不以静态机会冒充 A/B 收益。
4. 总部汇报使用 [当前阶段报告](../experiments/tv_optimization_delivery_2026_12_09/REPORT.md)、[技术矩阵](../experiments/tv_optimization_delivery_2026_12_09/TECH_MATRIX_15.md)和[输入状态](../experiments/tv_optimization_delivery_2026_12_09/TV_INPUT_STATUS.md)，逐项注明 RPi4 实测、历史机制验证、源码支持或 NOT_TESTED/BLOCKED。
