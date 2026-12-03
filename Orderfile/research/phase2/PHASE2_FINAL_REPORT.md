# Phase 2 结项报告

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**验收建议 `PASS_WITH_OPEN_ISSUES`。** Validator v0 已冻结。Tizen LLVM/LLD 22.1.8 的 ARMv7l 小型 ELF 对照确认了显式排序、CDSort 残余排序、长跳转 thunk 变化以及合成 Temporal 的 Offline/Native BP 消费路径。真实组件的布局收益、产品性能和 ARM32 Temporal 端到端运行仍待验证。Phase 2.3 只核对既有数据、源码和发布 RPM。

## 证据与覆盖范围

| 范围 | 结果及证据等级 | 仍待取证 |
|---|---|---|
| Validator v0a/v0b | **实物＋派生夹具。** v0a 六项回归，14 份 manifest 的 42 个文件与冻结基线逐字节一致，4 个预期拒绝维持失败。v0b 14 份 manifest 双重离线重放，70 个输出逐字节一致。真实 ThinLTO promotion 通过 bitcode/IR、模块 hash 和 Map 关联。派生 Phase 0 输入用真实范围验证 Native/ThinLTO 各 16/16 B 及共享代码字节去重。 [Validator 验收](VALIDATOR_V0_REPORT.md) | V04 COMDAT/归档提取、V06 Outliner/MFS、V07 实物 ThinLTO 图和 RELA/CREL；真实目标 Phase 0 字节分母。 |
| 受控证据摘要 | — | — |
| FFmpeg AutoFDO | **实物。** 历史 既有先导实验 的 ARMv7l Thumb-2 FFmpeg 8.0.1 消费了同一锁定 sample profile。libavcodec/libavutil 的 AppliedSamples 正数记录分别为 1,959/70。八个 AFDO ET_REL 有 89 条 CGProfile、178 条重定位，总权重 305；12 条跨同对象不同执行节，31 条 callee 最终为本 DSO 动态 UND。 [消费档案](../../PUBLIC_ARCHIVE.md) · [图统计](../../PUBLIC_ARCHIVE.md) | 发布链接的有效最终图、CDSort 生效和布局收益。对象记录使用编译期边及权重。 [数据流](../phase1/CGPROFILE_DATA_FLOW.md) |
| 2.2a / L0 | **实物＋推导。** V01/V09、V04/V05 的 GC/ICF、V07 的 ARM REL 输入、V08/V11 的图过滤及跨 ISD、V12 的 range/state/阈值控制均覆盖对应实物。 [用例和边界](evidence/2.2a/audit/TEST_RESULTS.md) | 产品或 ThinLTO 块的同等证据。 |
| 2.2b / L0 | **实物＋推导。** 通过 V09 残余和 V10 BP 实物测试、缺 profile/冲突参数预期拒绝和空 trace 控制。BP 的精确 membership/rank 和真实运行轨迹为 UNKNOWN。 [用例和边界](evidence/2.2b/audit/TEST_RESULTS.md) | 真实 ARM32 raw profile 落盘及目标 G2/G3。 |

## 布局、体积与构建资源

以下页数基于固定符号范围或整个可执行 PT_LOAD 的静态 VA/file footprint。两个页粒度依次为 4K/64K，所列 VA/file 数恰好相同。wall 是每变体 3 次的中位数，含 wrapper 开销。RSS 是同组 GNU time 峰值的最大值，反映主机链接资源。各组的绝对数、配对值、ELF SHA256 和 Build ID 已合并入 TSV。 [对照总表](NATIVE_LAYOUT_EVALUATION.tsv)

| 既有实物 | 布局和页覆盖 | .text / Thunk / Padding / ELF | Link wall 与 Peak RSS |
|---|---|---|---|
| 2.2a core，A1/A2/B0/B1 | core 有 7 条原始边，总权重 1,304，有效热对累计 1,280。A2、B1 的热对相邻，B1 保留 B0 的两个名单命中及同 ISD 次序。整个执行段和热对均为 1/1 页。无图 A1/A2 的 ELF 字节相同。 | 各 24 B / 0 条、0 B / 0 B / 1,244 B。 | 7.574–7.662 ms，47,504–47,872 KiB。 |
| 2.2a ARM32 stress，A2−A1 和 B1−B0 | 显式名单次序保持，残余远调用对由 2/2 页变为 1/1 页。整个执行段保持 4,098/257 页，`.ARM.exidx` 16 B。 | 16,781,360→16,781,348 B；2→1 条、20→10 B，少 1 条 range thunk，1 条 interworking 保留；4→2 B；16,782,720→16,782,640 B。增量依次为 −12 B、−1 条/−10 B、−2 B、−80 B。 | A1→A2 为 32.836→32.268 ms、80,396→80,716 KiB；B0→B1 为 33.312→32.137 ms、80,460→80,788 KiB。 |
| 2.2b Temporal，A1/A2/E0/E1/F0 | 固定四名启动范围均为 2/2 页，执行段均为 18/2 页。固定 Offline 精确三名在 E0/E1 由 2/2 页变为 1/1 页。固定 residual pair 在 A2/E1 由 2/2 页变为 1/1 页。F0 的这两个子集仍为 2/2 页。 | 五组各 69,664 B / 0 条、0 B / 0 B / 70,848 B，Thumb 分支直接命中。 | 7.613–7.993 ms，47,188–48,020 KiB，F0 较 A1 为 +0.039 ms / +768 KiB。 |

2.2a 的 B0/B1 在各夹具均精确命中 2/3 个去重条目，1 对 ISD 内比较无反序；缺失和重复诊断保留。双 ISD 例中热边可进图，重排仍保留端点所属域。压力夹具隔离了 range 与 interworking thunk，额外 ICF-off 控制验证阈值的低于、等于和高于三种情况。 [2.2a 排序及门禁](PHASE2_2A_REPORT.md) · [Thunk 归因](THUNK_ANALYSIS.md)

2.2b 的 E0/E1 只精确命中 3/5 个名字，3 对同 ISD 比较无反序。局部 `pair_tail` 把 8 B 共享节带入显式前缀，命中的输入节共 16 B。F0 使用 live section 代表名以及 root name，在本例纳入合成的 `boot_leaf.llvm.42`，verbose 报告 3 个启动节、12 B。F0 的名字选择、节粒度和构窗均与 E0 有差异。差异无法单独归因到分区 Cost Function。F0 日志的 16 KiB 顺接页面积 5 是模型输出，真实页触达、缺页和精确 BP 成员均为 UNKNOWN。 [2.2b 证据](PHASE2_2B_REPORT.md) · [BP 模型](../phase1/BP_REPLAY_FEASIBILITY.md)

13 个主组各重复链接 3 次，共 39 次，组内 ELF、Map 和诊断 SHA256 一致。2.2a core/stress 和 2.2b E1/F0 各有 10 个 Validator 文件逐字节一致。2.2b 七个 profile case 各做双重生成。容量 8 的正逆序 profile 哈希有差异、生成的名单一致；容量 2 时，4 个 trace 的输入顺序改变保留集和名单。部署需冻结 input order、reservoir 和长度。 [2.2a Validator 重放](evidence/2.2a/audit/validator-replay.json) · [2.2b Validator 重放](evidence/2.2b/audit/validator-replay.json) · [Trace 敏感性](evidence/2.2b/audit/PROFILE_SENSITIVITY.tsv)

历史 2.2a 完成轮为 7 次汇编、32 次链接，另加 4 次 ICF-off 阈值对照，产物目录约 272 MiB；2.2b 为 1 次汇编、18 次链接调用（含 2 次预期拒绝）、41 次 profile 工具调用，目录小于 24 MiB。Phase 2.3 重新核对了两阶段清单中 1,230 项归档的 SHA256、39 次主组链接收据及 TSV 汇总，全部通过。 [2.2a 资源](PHASE2_2A_REPORT.md#测试闭合与执行说明) · [2.2b 资源](PHASE2_2B_REPORT.md#测试闭合与-phase-23-准入) · [结项核验](evidence/2.3/summary-validation.txt)

此项证据留在受控档案。

## 技术路线与准入

| 路线 | 成熟度及 Phase 3 决策 |
|---|---|
| **AutoFDO + CDSort** | **GO，限 G0 后的 FFmpeg 单开关 L2。** 已有 ARMv7l SampleUse 和 ET_REL 图，且 L0 已验证图消费。优先在固定 AutoFDO 构建上隔离 LLD CDSort，确认有同 ISD 可排序边与实际位移后再评估真机。 |
| 受控证据摘要 | — |
| **Offline BP** | **HOLD 真实组件 L2。** `llvm-profdata order` 加显式列表已有 L0，诊断可审计。等真实 runtime、trace/profile 与 release 名字关联、可排序字节和 Phase 0 覆盖通过门禁，再进入 E0/E1。 |
| **Native Startup BP** | **HOLD 真实组件 L2。** L0 F0 验证真实 ELF 布局及 startup aggregate。真实 trace、代表节映射和运行收益待取证。内部逐节 membership/rank 通用恢复及 BP Replay 继续 HOLD。 |

ARM32 runtime 已从笼统的缺库定位到保留根未安装独立的 `compiler-rt` 包。与该根同 NEVR/源码的 Tizen 22.1.8-1.6 ARMv7l RPM，以及另一个 22.1.8-2.3 镜像快照的 RPM，均有带 timestamp hook 的 EABI5 archive。静态证据已补齐包供应与驱动查找，真实 ARM32 插桩、链接、运行和 raw trace 解码仍待验证。 [runtime 缺口及闭环计划](ARM32_TEMPORAL_RUNTIME_GAP.md)

**Phase 3 准入建议 `CONDITIONAL GO`。** 首先只批准 FFmpeg 的输入/身份冻结及后续经授权的 CDSort 受控对照。Temporal Runtime 单独过门禁，随后才考虑真实 E0/E1/F0。G1 的 L0 范围已通过；真实组件 G2、真机 G3 及生产刷新/回退 G4 等待其各自证据。 [Phase 3 执行计划](PHASE3_EXECUTION_PLAN.md) · [开放问题](../phase1/OPEN_ISSUES.md)
