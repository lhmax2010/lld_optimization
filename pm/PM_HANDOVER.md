# LLVM/LLD 轻量化研发交接

更新时间：2026-12-09（America/Los_Angeles）。目标产品是 TV Tizen；当前构建、镜像与运行验证平台是 **RPi4 Tizen headed ARMv7l**。TV 产品尚未完成 LLD 适配。所有现有量化收益只适用于各自的 RPi4 或受控 RPM 实验，不能记为 TV 产品收益。内部 TV 源码、配置、设备记录和二进制不在本仓库发布。

## 已完成且保留的成果

| 方向 | 已验证事实 | 适用范围与交付状态 | 证据 |
|---|---|---|---|
| Guarded RELR | RPi4 实验镜像新增 1,329 个 RELR ELF；配对 ELF 合计 −6,783,840 B、动态重定位表 −6,918,456 B。镜像下载包 +117,941 B，存在 Base 输入漂移，不可归因为严格单变量镜像收益。 | 旧实验镜像与局部真机数据有效；正式 `tizen_base` 移植的本地 LLD 回归 2,557 项通过，尚未正式合入。 | [阶段报告](../experiments/tv_optimization_delivery_2026_12_09/REPORT.md)、[交付矩阵](../experiments/comprehensive_delivery_batch_01/DELIVERY_MATRIX.md) |
| Safe ICF | 旧 RPi4 镜像 `.text` 合计 −2,613,884 B；下载包 +459,867 B。 | 旧收益先于 ARM EHABI 正确性修复；修复版镜像收益仍 UNKNOWN。独立正确性补丁本地 check-lld 2,559 项通过，尚未正式合入。 | [阶段报告](../experiments/tv_optimization_delivery_2026_12_09/REPORT.md)、[交付矩阵](../experiments/comprehensive_delivery_batch_01/DELIVERY_MATRIX.md) |
| ThinLTO | GStreamer 1.24.11 的官方快照 GBS A/B 匹配 409/409 依赖；157 ELF −107,556 B，主 RPM +3,304 B。Dali3 新单变量 GBS A/B 匹配 459/459 依赖，454 个 bitcode 编译及 LLD backend 确认；核心 ELF −170,408 B，主 RPM +31,088 B，326 个弱导出消失。 | 平台默认关闭适配必须继续；Dali3 严格 ABI 未通过，不直接启用。 | [GStreamer A/B](../experiments/thinlto_gstreamer_product/REPORT.md)、[Dali3 ThinLTO](../experiments/dali3_multiopt_2026_12_09/THINLTO_RPM_REPORT.md) |
| 其他技术 | Dali3 C++ `-Oz`：核心 ELF −221,940 B、主 RPM −101,480 B，但严格 ABI 未通过；Machine Outliner：核心 ELF −25,248 B、主 RPM +16,820 B，动态 ABI 静态相同但 EHABI 语义未验证。Balanced Partitioning、Visibility 等旧证据保留。 | 均为 RPi4 包级静态结果；不能当作 TV 产品、PSS 或 CPU 收益，不全局启用。 | [Oz](../experiments/dali3_multiopt_2026_12_09/OZ_CPP_RPM_REPORT.md)、[Outliner](../experiments/dali3_multiopt_2026_12_09/OUTLINER_RPM_REPORT.md)、[15 项技术矩阵](../experiments/tv_optimization_delivery_2026_12_09/TECH_MATRIX_15.md) |

## 最新决策和当前任务

1. 以 RPi4 Baseline QuickBuild 1247737、Unified `20261203.094314`、Base `20261203.022926` 为当前匹配输入。代表组件优先为 Dali3 adaptor、GStreamer、Chromium、CoreCLR 和 RPi4 Kernel 6.12.80；TV 使用相应组件家族但版本可能不同。LWE、Bluetooth、EFL 不作为主要产品代表。
2. Dali3 官方 SRPM/spec 已校验；**GBS Baseline 与 C++ `-Oz`、ThinLTO、Machine Outliner 三个独立 Candidate 均构建成功**。459 个依赖 NEVRA、Clang/LLD 二进制哈希和 454/454 配对编译 argv 已固定；除各自受控变量外，原有 function/data sections、GC、`--as-needed` 和局部 visibility 均保持。`-Os` 仅在 Oz Candidate 的 C++ 编译中改为 `-Oz`。基线主 RPM 911,608 B、核心 ELF 2,205,408 B；详见 [Baseline](../experiments/dali3_multiopt_2026_12_09/REPORT.md) 和三个独立结果。Visibility 已有 454/454 项目编译启用 `-fvisibility=hidden`，不重复构建。原始 RPM、构建根、完整日志和进程 argv 留在当前 workspace，公开仓库只保存脱敏汇总及哈希。
3. RPi4 Kernel 源码、spec、`.config`、`zImage` 和 `Module.symvers` 已由匹配快照 SRPM/RPM 固定。该 ARM32 源码未选择 Clang LTO 所需的 Kconfig 架构能力，Kernel ThinLTO 为 BLOCKED，不强行加旗标。基于原 spec 的 DCE 和 Size 独立 Kconfig 差分及[高容量机器构建入口](../experiments/rpi4_kernel_dce_size/build_on_machine.sh)已生成；脚本仅过语法和输入门禁，实际构建、linker script/KMI/启动门禁均 NOT_TESTED。
4. GStreamer 不重复 ThinLTO A/B。一次使用真实 Core 链接输入的 `--exclude-libs=ALL` 单变量重链已完成：Baseline replay 与原 ELF SHA 完全一致，Candidate 也字节一致，体积/动态符号收益为 0，故该 Core 链接不推广此选项。RPM 和运行时未测。见[重链报告](../experiments/gstreamer_visibility_relink/REPORT.md)。
5. GStreamer Core 的真实 Thumb-2 对象硬件除法重放：代码节 −118 B，32 位除法 helper 重定位 39→0；**目标 CPU/ISA 覆盖未证实**，不推广。此前 Dali3 单对象 Outliner/Oz 数据保留，现由独立完整 RPM A/B 补充，但不替代 EHABI 语义、UI/插件功能及运行时性能门禁。GFM 和 Compiler-RT/Libunwind 保持既有停止条件。见[硬件除法](../experiments/gstreamer_hwdiv_object/REPORT.md)、[Outliner RPM](../experiments/dali3_multiopt_2026_12_09/OUTLINER_RPM_REPORT.md)与[Oz RPM](../experiments/dali3_multiopt_2026_12_09/OZ_CPP_RPM_REPORT.md)。
6. RELR 正式分支评审与 Safe ICF EHABI 正确性评审独立推进，未获评审/产品授权前不全局启用。

## 阻塞与准入

- 当前工作机 30 GiB RAM，2026-12-09 构建前约 18 GiB available，4 GiB swap 基本占满；GBS 设 `--threads=1`、Dali spec `jobs=2`。大型 Kernel、Chromium、CoreCLR 构建转交有资源预算的内网机器；不要求当前主机 SSH 控制。
- Dali3 的正常图形认证已由用户完成，单个私有 user/mount namespace 中的顺序构建全部成功并退出；[脱敏准入记录](../experiments/dali3_multiopt_2026_12_09/BUILD_ADMISSION.md)不包含凭据。后续没有待运行的 Dali3 Candidate 构建。
- 高性能机器仍需实际工作路径、可访问的已匹配 Base/Unified 仓库、Clang/LLD 二进制哈希及构建资源限额。可执行的 RPi4 Guide 在 [构建目录](../build_guides/tv_optimization/README.md)；合成脚本自测不算实际构建。
- Dali/Kernel 的 ABI、EHABI、功能、安全、模块及运行时门禁分别执行。没有真机数据的静态体积变化不得写成 PSS 或性能收益。本轮不连接设备、不刷机、不启动 QuickBuild。

## 下一步与证据索引

1. Dali3 三个 Candidate 的构建和静态 A/B 已完成；组件 owner 需复核 Oz/ThinLTO 的动态弱导出、版本依赖及插件消费者，并执行 UI/graphics、异常展开和性能/内存门禁。Outliner 仅在实际业务净收益明确且 EHABI 安全时考虑定向启用。
2. Kernel DCE/Size 仅由具备资源的内网机器按现有脚本独立构建；当前构建及模块/KMI/启动结果仍 NOT_TESTED。ARM32 ThinLTO 继续保持 Kconfig BLOCKED。
3. GStreamer Hardware Divide、GFM、Compiler-RT/Libunwind 保持既有证据与停止条件，不以对象级静态机会冒充系统收益。
4. 总部汇报使用 [当前阶段报告](../experiments/tv_optimization_delivery_2026_12_09/REPORT.md)、[技术矩阵](../experiments/tv_optimization_delivery_2026_12_09/TECH_MATRIX_15.md)和[输入状态](../experiments/tv_optimization_delivery_2026_12_09/TV_INPUT_STATUS.md)，逐项注明 RPi4 实测、历史机制验证、源码支持或 NOT_TESTED/BLOCKED。
