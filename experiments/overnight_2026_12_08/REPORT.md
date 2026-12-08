# LLVM/LLD 适配与系统轻量化：2026-12-08 夜间研发结果

## Executive Summary

本轮完成了 RE2 的局部 ThinLTO 单变量 RPM A/B、ARM EHABI ICF 修复的一个新正确性边界及 LWE 已有对象重链，并对 Guarded RELR 集成、Global Function Merging、ARM CPU tune 和 DSO 热点作了有界验证。**没有获得新的真机性能收益数据**：授权的 `.26` 在准入时 CPU3 六秒窗口约 95.3% 忙，无法确认独占及稳定，因此 HarfBuzz/FFmpeg/RE2 设备测试全部停止。没有连接其他设备、切换 SDB root、上传载荷或更改系统配置。各项独立报告和精选证据均已分阶段推送研究仓库 `main`，没有 PR、Gerrit 或 QuickBuild。

最明确的新结果是 RE2 在同一旧 GBS 根和官方校验过的 Abseil 依赖下完成两侧 RPM：ThinLTO 的 22/22 个 shared-library 对象为 bitcode、实际 LLD 接收 `-plugin-opt=thinlto`，主 RPM `−37,532 B (−4.00%)`，`.text −4,552 B (−4.28%)`，固定 RE2 功能输出一致。**该根只有 14/117 个 RE2 构建依赖与官方目标快照 NEVR 完全相同**，故这是局部成对结果，不是官方镜像收益。

Safe ICF 修复候选新增发现 ARM REL `.ARM.exidx` PREL31 隐式 addend 未纳入等价条件：同机器码、同 CANTUNWIND 字但 unwind 起点不同的节被错误折叠。独立修正版 LLD 阻止该折叠；4/4 定向 lit 通过。完整 `check-lld` 为 2,545 通过、636 不支持、2 失败；两失败在同配置未修改 ICF 的 Parent 中同样发生，属于已有下游默认 Safe ICF 与 legacy thunk 预期的冲突，不能称全绿。在复用的 LWE 1.5.11 对象上，修正版比旧候选少折叠 3,572 节、`.text +271,132 B`，但比完全关闭 ICF 仍少 `420,064 B` ELF。该对象来自既有 Machine Outliner 实验，**不代表当前 1.6.0 镜像**。

## 各任务结论及证据

| Task | 本轮结果 | 决策 / 阻塞 |
|---|---|---|
| [A 设备准入](task_a/REPORT.md) | `.26` 身份与快照只读确认；CPU3 约 95.3% 忙，六秒窗口不能排除既有链路波动 | **BLOCKED**；HarfBuzz、FFmpeg 真机性能/内存 NOT_TESTED。独占和稳定性恢复前不运行。 |
| [B RE2](task_b/REPORT.md) | 同旧根局部 A/B RPM 均成功；bitcode/backend/LLD、规范化导出和 QEMU 功能通过；主 RPM −4.00% | **Conditional Go** 到匹配根及稳定设备 pilot；官方快照复现 BLOCKED。 |
| [C EHABI ICF](task_c/REPORT.md) | PREL31 addend 缺口修正；4/4 定向 lit；3,183 项完整 suite 中 2 项 Parent 同样失败；LWE 对象重链 | **Conditional Go** 到正式代码评审与异常路径验证；默认产品启用 BLOCKED。 |
| [D Guarded RELR](task_d/REPORT.md) | 正式分支仍为实验提交的直接 Parent；已有六文件补丁可应用；安全/回滚门禁审查 | **Conditional Go** 到正式评审；产品推广 BLOCKED。 |
| [E Global Function Merging](task_e/REPORT.md) | ARM32 ELF 本地 helper 与 `__llvm_merge`/`llvm-cgdata` 生效；合成 PIC 链接 `.text +8 B`、EHABI +16 B | **No-Go** 扩大到包，当前无净轻量化证据。 |
| [F CPU tune](task_f/REPORT.md) | Cortex-A8/A9/A72 只改 `-mtune` 的固定 ARMv7 样本汇编/对象哈希完全相同 | **No-Go** 代表包构建；不提高 ISA baseline。 |
| [G DSO](task_g/REPORT.md) | 复用 G0 精确 SHA 联合 Chromium/V8，另列 libgio/libblkid 身份不匹配 | 仅 **owner 诊断清单**；无可归因内存收益或安全删减依据。 |

## ThinLTO 已验证 RPM 综合口径

下表复用既有 [平台适配](../thinlto_platform/REPORT.md)、[三包真机 pilot](../thinlto_runtime_rpm/device_pilot_192_168_108_26/REPORT.md)、[HarfBuzz/FFmpeg](../thinlto_public_perf/REPORT.md)，加上本轮 RE2。不同实验构建根、快照和工作负载不同，不能横向相加；百分比为各自 RPM 实测，不是镜像或 PSS 效应。

| 包/组件 | 主 RPM 变化 | 真实 ARM 性能及局部内存 | 兼容性要点 | 阶段决策 |
|---|---:|---|---|---|
| nsjail | −0.08% | 未测 | 静态 ABI/硬化和 QEMU `--help`；完整安全功能未测 | No-Go：体积收益极小 |
| libphonenumber | −3,612 B / 784,144 B | 未测 | 332 个弱动态导出消失、2 个新增；严格导出 ABI FAIL | BLOCKED |
| LWE common / TV 1.5.11 | +0.69% / +0.72% | 未测 | `.text` 增大，弱导出及历史 GC 风险待 owner 关闭 | BLOCKED |
| libwebp | +20.90% | 真机中位 wall −0.23%；主 DSO+sharpyuv 映射 PSS 208→224 KiB | 功能输出通过；设备环境不稳定，未证显著性能收益 | No-Go |
| libpng | +16.92% | 真机中位 wall +0.09%；库映射 PSS 128→132 KiB | 功能通过；无性能收益 | No-Go |
| json-c | +6.29% | 真机中位 wall +1.26%；库映射 PSS 48→48 KiB | 固定 JSON 输出通过；观察到变慢 | No-Go |
| HarfBuzz | −7.78%（运行 RPM 合计） | 本轮 NOT_TESTED | `libharfbuzz-subset` 新增 `libgcc_s.so.1`/`GCC_3.5` 需求；静态/QEMU 冒烟通过 | Conditional Go，仅稳定设备 pilot |
| FFmpeg | +5.61%（运行 RPM 合计） | 本轮 NOT_TESTED | AAC QEMU 功能一致；完整 executable/DSO 生效但体积回退 | Conditional Go 仅性能 pilot；镜像 No-Go |
| RE2 20250812-1 | −4.00%（局部配对） | 本轮 NOT_TESTED | 82 个规范化公开导出一致；QEMU `FullMatch` 1000/1000；官方依赖根漂移 | Conditional Go，先匹配根和设备 |

三包旧真机 pilot 的 20 次/侧数据不满足产品级性能归因；当时 CPU2 负载和 Ethernet 波动已记录，本轮又看到 CPU3 异常。QEMU 耗时未进入任何 ARM 性能结论。HarfBuzz `−7.78%`、FFmpeg `+5.61%` 和 RE2 `−4.00%` 不能简单合计为镜像收益。RE2 的旧根工具链 RPM release 不匹配官方 20261203 快照；其编译/链接优化等级保持原有 `-Os`，其他共同隔离适配两侧相同。

## 集成状态、风险及最小下一步

1. **ThinLTO：** 平台机制和包级 backend 已证明，但当前首批性能候选尚无可重复且收益足以覆盖 ABI、内存和体积代价的真实 ARM 证据。待 `.26` owner 确认独占、CPU/链路稳定，先按既有 RUNBOOK 对 HarfBuzz 做两组交替测试，再决定是否扩大到五组；FFmpeg 和 RE2 均以相同准入为前提。为正式 QB 只针对明确候选恢复 Base `20261203.022926` / Unified `20261203.094314` 的精确依赖闭包，不恢复整个发行版。HarfBuzz 新 `libgcc_s` 需求须先通过目标 loader/消费者门禁。
2. **Safe ICF：** 将原候选补丁与本轮 PREL31 addend guard 一起评审。修正版 LWE 对象仍有体积价值，但相对旧候选损失明显；必须审查 ARM EHABI C++ handler/LSDA、实际组件异常功能和 1.6.0 同版本对象，处理标准套件两个继承失败后再考虑默认策略。现有链接只有静态 EHABI 格式验证，不是运行时异常正确性证明。
3. **Guarded RELR：** 匹配镜像已有 1,329 个新增 RELR ELF、动态重定位表 `−6,918,456 B`、ELF `−6,783,840 B`，但下载镜像 tar.gz `+117,941 B`。正式分支当前是实验提交 Parent，现有 Guard 比 Clang/project 宏更能检查链接输入及 loader ABI；显式 `-z nopack` 与旧 `--pack-dyn-relocs=relr` 的组合不能当作万能 opt-out。权限完整性服务差异、业务安全负例、OTA/降级仍 BLOCKED；不得宣布产品 No-Regression PASS。
4. **新方向：** Global Function Merging 能在 ARM32 ELF 运行，但本合成例净增代码/展开表；无包级扩大理由。CPU `-mtune` 三种选择在当前样本完全同码，缺少产品 SoC 清单时不变更 `-march` 或浮点 ABI。DSO visibility/依赖仅提交精确身份的 owner 热点；不能根据动态符号大小或多进程 RSS 求和直接估算物理内存收益。

## 真机与工作区状态

只访问 `.26`，只读 `owner` 模式做准入；没有创建远端目录、上传文件、启动目标测试程序或测试进程，故不存在**本轮创建的**远端进程/文件需要清理。未请求 root，也无需恢复权限。设备在发现 CPU3 高负载后未继续访问；**没有在结束时重新读取设备状态**，其他会话或系统进程状态仍为 UNKNOWN。宿主隔离构建、QEMU 功能测试和 LLD 链接子进程均已退出；未触碰其他会话的进程。大体积 LLD/LWE ELF、完整 unwind 输出和现有 root 保留在本 workspace，GitHub 只推送精选日志、RPM、脚本、补丁、摘要和哈希；没有凭据、PR 或上游提交。

## 本周可复用研发成果

- 首次在复用旧 GBS 根中以官方校验的 Abseil 依赖完成 RE2 原生/ThinLTO 成对 RPM，确认 backend、ABI/硬化、EHABI 格式及固定功能输出；明确了官方依赖根漂移的准入缺口。
- 找到并在独立 LLD 上修正 ARM EHABI ICF 的 PREL31 隐式 addend 漏检；新 lit fail-to-pass，保留合法等价折叠，并以同配置 Parent 排除了两项现存标准失败的新增回归归因。
- 用已保存的 LWE 对象量化正确性修复成本和剩余 ICF 价值；没有用旧 1.5.11 结果代替 1.6.0 产品镜像。
- 证实 Global Function Merging/CGData 的最小 ARM ELF 路径，同时以实际代码增量停止无价值扩大；CPU tune 样本同码，DSO 候选经设备 SHA 精确身份筛选。

各任务原始命令、差异、数据和哈希见相应子目录。状态机见 [`STATUS.json`](STATUS.json)。
