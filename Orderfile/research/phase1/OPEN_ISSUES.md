# Phase 1 开放问题

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

2026-12-03 更新。Phase 1 和 Phase 2 已验收，Phase 3.3a 已完成静态整理。下方保留历次基线和收据。当前剩余范围如下。

| 关联问题 | 已补证与仍开放的范围 |
|---|---|
| O3 / O9 · CGProfile 与排位 | FFmpeg 3.1 已在实际闭包核对 152 条 raw 记录，对应 87 条有效节对；E1 有投影与最终地址证据。下方 89 条是历史八对象子集。实际 WebEngine 图、有效 ISD、配置和效果保持 UNKNOWN。 [图闭包](../phase3/CGPROFILE_EFFECTIVENESS.md) · [E1](../phase3/RESIDUAL_CDSORT_ANALYSIS.md) |
| O10 · F0 和 BP Replay | FFmpeg 发现跨 TU 的 Root 冲突；实际 Native BP 成员和排位仍 UNKNOWN。F0、J0/J1 均 HOLD。 [研究路线](../phase3/LLVM_ENHANCEMENT_ROADMAP.md) |
| O11 / O17 · Temporal | ARM32 最小 Runtime 和 FFmpeg 单线程真实 profile 已在固定 QEMU 条件验收；WebEngine 同源 trace、阶段边界、多线程 Timestamp 语义与实机验证仍开放。 [Runtime](../phase3/PHASE3_2A_TEMPORAL_RUNTIME_REPORT.md) · [FFmpeg profile](../phase3/PHASE3_2B1_REPORT.md) |
| O12 / O13 · 产品与设备 | FFmpeg A1/A2/E0/E1 的静态布局、ABI、页足迹和 QEMU 像素输出已冻结。目标产品部署数据与实机结果仍为 UNKNOWN；FFmpeg L3 等待 PMU 恢复及新 pilot。 [L3 计划](../phase3/PHASE3_L3_EXECUTION_PLAN.md) · [产品数据](WEBENGINE_DATA_REQUEST.md) |

[Phase 1](PHASE1_FINAL_REPORT.md) · [Phase 2 结项](../phase2/PHASE2_FINAL_REPORT.md) · [Phase 3 总结](../phase3/PHASE3_SUMMARY.md)

| ID / 优先级 | 当前证据与 UNKNOWN 范围 | 请求对象与关闭条件 | 影响 |
|---|---|---|---|
| 受控证据摘要 | — | — | — |
| O3 / P0 | 部分关闭。FFmpeg 89 条图记录格式已验；28 条 peer-only 与 3 条无候选边的 callee 均在所属 DSO 最终 dynsym 为 UND。46 条同 DSO 候选中 32 DEF、14 ABSENT。实际进图解析、linker、CDSort 和 WebEngine 产消仍 UNKNOWN。 | AutoFDO、WebEngine。提供同一构建的已保留 ET_REL/ThinLTO backend 对象、展开 argv、图诊断、map/ELF；对 WebEngine 另给 profile 类型和 SHA。 | CDSort 和自动布局归因。 [端点实物](../../PUBLIC_ARCHIVE.md) · [解释](CGPROFILE_DATA_FLOW.md) |
| O4 / P0 | 旧 SRPM 的补丁清单和两个 Base 的固定 Git 源码可核验。实际发布的 `22.1.8-2.3` 与 `22.1.8-1.7` SRPM 的 Source0 完整哈希、生成补丁和应用日志未复核。本地 OBS 项目配置副本对应的精确 revision 亦为 UNKNOWN。 | Toolchain/OBS。提供发布 SRPM 校验回执、Source0、生成 spec/patch 列表及 `%prep` 归档；提供具体快照的 project-config 或已展开宏。 | 对打包/发布字节作完整归因。所查固定源码的 42 文件已核验。 [源码身份](SOURCE_EVIDENCE_MATRIX.md#身份和平台补丁) |
| O5 / P1 | WebEngine 发布目标的 BP、Temporal trace、实际 PGO/AutoFDO、MFS、BOLT 状态 UNKNOWN。历史 x86_64 Clang BOLT 及 FFmpeg IP sample profile 已证实。 | WebEngine、PGO/BOLT 维护者。提供每个确有部署的目标的已保留命令、profile SHA/格式、trace 证据、优化日志及同 build ID 产物。AArch64 和内部 ARM32 port 单独确认。 | 现有布局叠加效果和后续实验的控制变量。 [工作流矩阵](TIZEN_LAYOUT_CONFIG_MATRIX.md) |
| 受控证据摘要 | — | — | — |
| O7 / P2 | 官方发布资产 digest 已吻合，本机未独立验证 detached signature 或 attestation。 | 如果评审要求独立信任链，再补签名/attestation 使用的信任根和校验回执。 | 当前官方 checksum 满足设计的归档口径。 [上游回执](../../evidence/source-provenance/upstream-verification.log) |
| 受控证据摘要 | — | — | — |
| O9 / P1 | 平台 22.1.8 的 `--print-symbol-order` 仅写出 HFSort/C³，无法提供实际 CDSort 或 BP rank。WP1.3 核实 BP verbose 只有汇总，map/ELF 对一般情形无法唯一恢复 BP membership/rank，相关数据需求见 O10。 | Toolchain/Validator 维护者。先盘点已有可归因的 map、ISD 和符号解析记录；证据不足时把残余顺序标记 UNKNOWN。任何新增诊断实现与数据采集需另行批准。 | Validator 的残余排名归因与 BP replay。 [源码路径](CGPROFILE_DATA_FLOW.md#从-elf-到排版) · [BP 重放](BP_REPLAY_FEASIBILITY.md) · [指标](ORDERFILE_VALIDATOR_SPEC.md#指标与门禁) |
| O10 / P0（J0/J1） | F0 精确 BP 成员及每 ISD 排位、精确名单可表示性均 UNKNOWN。现有 verbose + map + ELF 一般不可逆，本地无绑定目标的 F0 档案。J0/J1 保持 BLOCKED。 | WebEngine/Toolchain。先提供同一 F0 构建的 trace、完整输入、post-ICF 代表和逐节 membership/rank（或可证明的正向恢复材料）、ISD、map/ELF。确认名单无外溢命中。证据仍缺时再审阅最小诊断，不预先要求 LLVM patch。 | 只有 J0 验收后才考虑 J1。当前可用 E0/E1/F0 原生对照路径无此重放依赖。 [BP 重放](BP_REPLAY_FEASIBILITY.md) |
| O11 / P0（E/F 实验归因） | 与目标绑定的 Temporal IRPGO 原始 trace、保留/截断口径与 phase 对齐为 UNKNOWN。FFmpeg 的 IP sample profile 与 89 条派生 CGProfile 记录无 Temporal IRPGO 首访问轨迹。WP1.4 从 FFmpeg raw 恢复采样时间，原有 extbinary 与 AArch64 PGO 小样仍无已证实的 Temporal 输入。 | WebEngine/采样维护者。提供既有 raw/merged profiles、工具和合并哈希、样本数、时间域、场景分层、业务 marker、截断与保留记录。 | 阻断真实 E/F layout 归因和 L3 的 Temporal lane。 [算法输入对照](ALGORITHM_COMPARISON_MATRIX.md) · [能力矩阵](PROFILE_CAPABILITY_MATRIX.md) |
| O12 / P1（后续原型） | 真实目标的 page/alignment/thunk 代价及 E/F 的互补收益尚无证据。现有 BP 模型分数不能验证实际 VM faults 或页面节省，ARM32 J1/J2 thunk 方向未实测。 | WebEngine、Toolchain 和测量维护者。匹配同构建的已保留 trace、ELF/map/relocs 与平台页面模型，获得 E/F/必要时 J0/J1 的配对证据后再决定外置原型或 G5。 | 暂不进入 page/thunk 算法实现或 LLVM layout patch。 [缺口与顺序](LLVM_OPTIMIZATION_GAP_ANALYSIS.md) |
| O13 / P0（WebEngine startup） | 当前没有可用于目标 WebEngine 的同源 raw、phase 0/1 markers 及可比较入口参考。FFmpeg 三次及 AArch64 小样仅能度量各自覆盖，产品首序召回与训练项身份为 UNKNOWN。 | WebEngine、采样维护者。提供已有 `perf.data`、事件/时钟、场景和 phase、同一目标的 ELF/debuginfo、Build ID 与经确认的 phase 入口参考。验证 instrumented→release 名称与段归属，列出截断和歧义。 | 工具层 L1/L2 可做离线验证。产品启动与 L3 的效果结论待证。 [PoC C](SAMPLING_ORDERFILE_POC_SPEC.md#最小数据与比较方式) |
| 受控证据摘要 | — | — | — |
| O16 / P1（时钟和丢样） | 审计的原始区域无两类已编码 loss 记录，M1 转换 JSON 的 lost/completeness 分母依然 UNKNOWN。可解码 ns，显式跨源时钟域与业务 marker 对齐未证实。 | 采样维护者。提供已保留的 clock/domain 配置、phase 同域收据、read lost 或 ring buffer/task-loss 诊断及分母。后续判定可见丢样与未观测事件的范围。 | 影响 L2/L3 对比和首序可靠性，不阻止有清楚标签的 run 内探索。 [原始记录](../../PUBLIC_ARCHIVE.md) · [质量报告](../../PUBLIC_ARCHIVE.md) |

## 按实验路径跟进

| 路径 | 进入条件与留档 |
|---|---|
| Phase 2.1 最小离线验证 | 固定已保留 ARMv7l 夹具的工具和配套 argv/map/ELF、预期与报告接口。缺同构建的 ThinLTO 物理 backend 对象时标记其 input section provenance UNKNOWN。O1–O16 各自留在下述路径。 |
| 产品 A0、B0/B1 和 G2 | 先追 O1/O2/O6 的实际目标身份、配置、消耗名单和配套产物。O4 是平台发布包来源，O8 是 bundled 源码比较。启用布局算法前补 O3/O5 对应证据。 |
| 产品 E0/E1/E2/F0 | 依赖 O11 的 Temporal trace；E1 另依赖 O3 的有效图；E2 依赖 O2 的唯一身份。没有有效图时只保留可解释的 E0/F0。 |
| J0/J1 与后续增强 | O9/O10 缺口维持阻断。O12 用于决定是否推进 page/thunk 外置原型；O13/O15/O16 阻断相应产品 Sampling/Hybrid 指标。O7、O14 可单独并行追踪。 |

[下游布局证据请求](WEBENGINE_DATA_REQUEST.md) · [技术决策及复审条件](WP1.5_TECHNICAL_DECISION.md#八项决策)

## Phase 2.1b 补证及阻塞范围

| 对应问题 | 离线新增证据与剩余门禁 |
|---|---|
| 受控证据摘要 | — |
| O3 / O9 · 实际图和布局 | 重新从原始 8 个对象解析 89 条记录、178 个重定位及 305 权重。31 条最终 dynsym UND 仍只是最终引用证据。缺 ThinLTO graph backend、与实际链接绑定的 resolved endpoints、折叠/保留轨迹及 rank。V07-thinlto 和 V08-effect 阻断。 [对象级图](../../PUBLIC_ARCHIVE.md) |
| O5 / O11 · 编译变换和 BP | 派生 Outliner/MFS、BP 配置与冲突规则已通过。V06/V10 实际对照仍阻断。请求现成 transform 诊断、Temporal profile / argv / final map。同一 LLD 的诊断与输出需配对。O10 保持阻断，未做 BP Replay。 [测试](../phase2/evidence/v0b/TEST_RESULTS.md) |
| O12 / O13 · thunk 与 Phase 0 | 派生 ARM 边界及共享字节去重验证通过。未知的真实 ARM thunk 仍需 matched relocations、branch state 与 pre-placement ISD。无产品 Phase 0 字节分母。V12-link 阻断；已验证的静态 ELF 字节不推出运行时收益。 [整体验收](../phase2/VALIDATOR_V0_REPORT.md) |

## Phase 2.2a 关闭的本地验证

- **O3/O9 的 L0 部分。** 在同一 ARM ET_REL 和受控 flag 下验证显式名单、CDSort 残余、GC/ICF 和真实跨 ISD 位置。FFmpeg/产品的最终 rank 与链接来源尚未确定。V07 的 ThinLTO/RELA/CREL 分支仍缺实物。[CGProfile 与排序证据](../phase2/PHASE2_2A_REPORT.md#排序及-cgprofile-证据)
- **O12 的 L0 部分。** 夹具 V12-link 已证实 range 与 interworking thunk 的不同因果及低于/等于/高于 spacing 的触发边界。真实 WebEngine 节布局、thunk 与运行时局部性仍为 UNKNOWN。[Thunk 分析](../phase2/THUNK_ANALYSIS.md)
- **O11/O10 与其他架构。** 2.2a 没有 Temporal BP、BP Replay 或 AArch64/产品运行。相关 BLOCKED 继续作为后续门禁。[测试结果](../phase2/evidence/2.2a/audit/TEST_RESULTS.md)

## Phase 2.2b 补证

- **O11 的 L0 消费部分。** 真实 ARMv7l ELF 已验证同一合成 indexed profdata 的 Offline 与 Native BP，包含 max length、reservoir 和输入顺序的复现记录。实际 runtime 门禁仍缺与 target 和 ABI 对应的 compiler-rt profile archive 及真实 raw 输出，查验的 resource dir 中缺选中的 archive。[Temporal 输入和准入](../phase2/TEMPORAL_PROFILE_VALIDATION.md)
- **O9/O10。** F0 有 native startup 聚合和最终 section 布局。没有导出成员/内部 rank，没有 BP Replay，J0/J1 仍阻断。实际产品的 BP/CG 布局组合待对应 build/trace 同源证据。[真实布局证据](../phase2/PHASE2_2B_REPORT.md)
- **O12/O13。** 固定启动范围的 4K/64K 页数没有组间变化。选定子集有可说明的布局差异，业务阶段以及真实缺页收益仍为 UNKNOWN。[固定口径](../phase2/evidence/2.2b/audit/BP_COMPARISON.tsv)

## Phase 2.3 结项更新

| ID | 已关闭或补证范围 | 开放及关闭条件 |
|---|---|---|
| O17 / P0（ARM32 Temporal runtime 路线） | **保留根缺库归因已关闭。** 同版 22.1.8-1.6 和发布 22.1.8-2.3 的 ARMv7l compiler-rt RPM 都含 EABI5 的 `libclang_rt.profile-arm.a`。缺包由 RPM DB 和两类路径检查证明。 | **运行仍 BLOCKED。** 工具链/运行维护者在批准的 staging sysroot 选用匹配 RPM，验证实际 driver/linker 选择、ABI、runtime 落盘、两个真实首次访问序列及同版解码。具体产品包组成仍为 UNKNOWN。仅卡住 Temporal E/F。 [T0–T3](../phase2/ARM32_TEMPORAL_RUNTIME_GAP.md) |
| O3 / O9（真实 FFmpeg CDSort） | 原有 89 条 ARM REL 记录与 L0 原生图消费证据齐备。 | 需要固定 AutoFDO 的完整 FFmpeg 对象/最终 argv、同 Build ID 的 map/ELF/调试信息、可用的 live 同 ISD 边及实际地址对照。无有效图时保留基线，暂停设备实验。 [Phase 3.1](../phase2/PHASE3_EXECUTION_PLAN.md#分阶段对照) |
| O10 / O11（产品 BP 与 trace） | 合成 fixture 的匹配差异、startup aggregate 和残余已关闭 L0。 | 真实训练相位、release 身份和代表节覆盖需由真实 R/E/F 数据证明。精确一般 membership、BP Replay 和 J0/J1 仍 HOLD。 [结项](../phase2/PHASE2_FINAL_REPORT.md) |
| O12 / O13（真实收益） | L0 压力例的 thunk、静态页和大小差值已知。 | 真实组件的启动、faults、.text RSS/PSS、CPU、ABI/功能和 RPM/镜像影响仍 UNKNOWN。需命中相同部署身份的配对真机证据，先过 L2/G2。 [放行门禁](../phase2/PHASE3_EXECUTION_PLAN.md#放行测量与回退) |
