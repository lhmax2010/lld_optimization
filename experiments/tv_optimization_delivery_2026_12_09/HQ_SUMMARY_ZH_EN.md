# TV Platform + Kernel LLVM/LLD 研发阶段汇报（2026-12-09）

## 中文简报

**已完成的实际交付：** Guarded RELR 六文件补丁已移植到当前 `tizen_base` 并在独立 LLD 22.1.8 构建中通过 2,557 项标准测试；ARM EHABI ICF 正确性补丁已与默认启用策略分离，6 项重点用例及 2,559 项标准测试通过；ThinLTO 默认关闭的平台配置补丁可在当前 QB 配置 master 干净应用，已有 16/16 宏展开验证。三者是**本地可评审材料**，尚未正式合入、未获准产品默认启用。

**已量化但有边界的实验结果：** 在 headed ARMv7l 实验镜像配对中，RELR 新增覆盖 1,329 个 ELF，配对 ELF 总大小 −6,783,840 B、动态重定位节 −6,918,456 B；下载压缩包反而 +117,941 B，且 Base 输入存在漂移。旧 Safe ICF 镜像 `.text` 合计 −2,613,884 B，但该镜像早于 EHABI 正确性修复。GStreamer 1.24.11 ThinLTO 包级 A/B 的 157 个 ELF 合计 −107,556 B、主 RPM +3,304 B，存在一个弱导出差异待组件 owner 处理。早期 RPi4 geocoding 库映射 PSS −65.03% 为局部实测，不代表整机或 TV 产品收益。

**真实 TV 产品核验：** 有界只读检查确认 Tizen 10 TV/ARMv7l、4 KiB 页面、Kernel 6.12.60，以及 Chromium、CoreCLR、GStreamer、Dali2 已安装。设备当时 degraded 且负载异常，因此未取得可信的 TV 性能、PSS 或业务热点数据；产品版本与 headed 实验镜像不同，历史收益不能直接归因于 TV。

**研发覆盖：** 15 项技术均形成证据等级、代表对象与下一门槛；其中 ARM 硬件除法、Global Function Merging、LLVM Runtime、Visibility/DSO 和 Kernel 优化均保留了可复核的机会或停止条件，没有虚构体积/性能收益。主要 TV 候选调整为 Dali2、Kernel 6.12.60、GStreamer、Chromium/Web 和 CoreCLR。LWE、Bluetooth、EFL、Dali3 不作为 TV 代表对象。

**内网并行准备：** 已提供 Dali2、Kernel、GStreamer、Chromium、CoreCLR 的统一 Baseline／独立多 Candidate Guide，含实际包条目与配置哈希验证、构建、分析和获准证据收集脚本；小型合成流程与语法预检是本地工具验证。内网大型构建尚未执行，Guide 标记 UNVALIDATED。当前主机没有实际 TV 镜像、完整源码和 Kernel `.config` 输入，TV 产品 A/B 结果为 BLOCKED。

**下一决策：** LLD/QB owner 评审三份独立补丁；TV owner 提供确切产品镜像清单、Dali2/Kernel 源码与配置、内部构建环境和业务测试入口；再执行同源同依赖单变量构建与 TV 功能、ABI、异常、安全、内存和性能验收。任何 Guide 或静态差值都不等于产品 No-Regression PASS。

## English executive summary

**Delivered local review material:** The six-file Guarded RELR change was ported to current formal `tizen_base`; an independent LLD 22.1.8 build passed 2,557 standard tests. The ARM EHABI ICF correctness fix was separated from the Safe ICF default policy and passed six focused and 2,559 standard tests. The default-off ThinLTO platform configuration applies cleanly to the current QB configuration master, with 16/16 prior macro checks. None has been formally merged or approved as a product default.

**Measured results, with scope:** In paired headed ARMv7l experimental images, Guarded RELR reached 1,329 additional ELF files and reduced total paired ELF bytes by 6,783,840 B and relocation-section bytes by 6,918,456 B; the download archive was 117,941 B larger, and Base inputs drifted. The old Safe ICF image reduced aggregate `.text` by 2,613,884 B **before** the EHABI fix. A GStreamer 1.24.11 component ThinLTO A/B reduced 157 paired ELF by 107,556 B in total while the main RPM grew 3,304 B and one weak export changed. Earlier RPi4 geocoding mapped-library PSS fell 65.03% in a local pilot; it is not a TV or system-wide result.

**Actual TV admission and next lane:** A bounded read-only check confirmed Tizen 10 TV/ARMv7l, 4 KiB pages, Kernel 6.12.60 and installed Chromium, CoreCLR, GStreamer and Dali2. The device was degraded and heavily loaded, so no reliable TV performance, PSS or workload exposure was measured. Fifteen techniques retain explicit evidence levels and stop gates. Dali2, Kernel, GStreamer, Chromium and CoreCLR are the representative targets. Internal-machine guides support one frozen Baseline and isolated single-variable Candidates with local identity checks and selected-evidence export. They passed only syntax and a tiny synthetic host test; no large internal build or actual TV A/B has run. Matched TV source/config/toolchain contracts remain blocked.

**Decision request:** Obtain LLD/QB owner review of the independent changes and an authorized TV product/kernel identity, then run component and device ABI, exception, security, functional, memory and performance gates. Do not promote experimental image size or a build Guide to product acceptance.
