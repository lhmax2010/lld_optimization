# Phase 2 最小执行计划

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

此项证据留在受控档案。

## 顺序、工量与退出物

| 步骤与工量 | 执行边界 | 退出物 |
|---|---|---|
| **2.1a Validator Core · 1–2 人日** | Orderfile 精确匹配、重复/歧义、ELF/map、ISD 符合度、4K/64K 静态 footprint、manifest/hash、Linker Capability Profile。涵盖 V01/V02/V05/V09/V11/V13，复用已有 ELF、argv、map、stderr 与派生文本负例。 | JSON/TSV/Markdown、可重复回归与来源清单。 |
| **2.1b Validator 扩展 · 2–3 人日** | 已增加 promotion/存活原因 provenance、phase 加权字节覆盖、CGProfile 原始端点与证据约束图统计、thunk 诊断边界。完成 V03/V04/V06–V08/V10/V12 离线回归。真实链接和跨构建 remap 仍依赖实物。 | 带来源的增强报告、扩展回归及 BLOCKED 范围。 |
| **2.2 L0 原生能力 · 3–5 人日** | G0-design/G0 评审和独立编译/链接授权后，先 ARMv7l A1/A2、B0/B1，再 E0/E1/F0。用小型真格式文字 Temporal fixture，固定 R。 | argv 差分、图/profile、map/ELF、Validator 结果与源码预期，提交限域 G1。 |
| **2.3 归档、布局质量与 Phase 3 决策 · 1–2 人日** | 汇总 G1 与未覆盖项，静态审阅布局质量、thunk 门禁与可复现性。产品候选依赖 HQ 输入。 | 实物索引、回退检查、产品候选及 blocker 收据，独立评审 Phase 3 / G2。 |

**Validator 共 3–5 人日，Phase 2 共 7–12 人日（评审后工程估算）**，替代 v1.2 粗估。Sampling 单独排期和估算。数据获取、队列、整包/镜像构建和产品实机验收另计。实验 G0-design/G0 仍需正式审阅，包括 P0 文档问题关闭、冻结协议和对应权限。[评审与整改](../phase2/REVIEW_CLOSURE_MATRIX.md) · [阻塞范围](WEBENGINE_DATA_REQUEST.md#阻塞项分级)

## Phase 2.1a 离线验收内容

此项证据留在受控档案。
2. 输入为 manifest、原始名单、ELF，及可取得的展开 argv、map、配对 debuginfo、linker payload/能力回执和诊断。报告 `N/M/O/U`、ISD 内可比对及反序、静态 VA/file 4K/64K 触页。数值来自 ELF 记录或有条件的推导，缺来源的项保留 UNKNOWN。phase 0 加权 byte 覆盖及原始图统计由 v0b 处理。
3. 回归用例最少覆盖正向 Native/ThinLTO 排序、promotion 裸名负例、重复/歧义、缺少 map/对象降级、错 Build ID 或空名单阻断等。负例通过派生的输入副本或 manifest 表达，记录归档 hash。重复运行同一 manifest 应产生相同的规范化结果，时间戳等易变元数据独立记录，证据原件只读。

此项证据留在受控档案。

## 授权后 L0 最小实验矩阵

先完成 A 对以证实图生效，再比较显式名单的覆盖和两条 Temporal 路径。核心矩阵为 7 个逻辑变体（A1/A2、B0/B1、E0/E1、F0），同一 R 尽可能共用对象及基线，负例直接复用小输入。v1.2 的 A0 保留为实际产品默认配置。L0 记录平台缺省作为语义核对，只有有效 argv、图及布局路径相同才与显式 A2 共用物理产物。

| 优先级 / 比较 | 唯一有意变化 | 判定和失败回退 |
|---|---|---|
| **P0 · A1/A2** | 用 `.cg_profile` 汇编指令构造同一非零有向对象图，参考 `lld/test/ELF/cgprofile-obj.s`。BP 关闭、无名单；仅从 `--call-graph-profile-sort=none` 切到 `cdsort`。 | 以已知不同 input section、同 output 且同 ISD 的有效边作正例，至少一组节次序应按 oracle 改变。另验空图、zero/self、跨输出/ISD 和 GC/ICF。FFmpeg 只用于已出现图格式的审计。无有效边记 `NOT_APPLICABLE`。覆盖 V07–V09。 |
| **P0 · A1/B0；B0/B1** | A1→B0 加一份留有未覆盖节的短名单；B0→B1 固定名单及 R，只启用对象图 CDSort。 | B0 必须体现名单内可排序节次序，B1 保持同 ISD 的显式优先级并改变预定残余节顺序。检查独立节、同名本地符号、ICF 代表、GC、独立 ISD、诊断与 raw/effective 分母。ARM 小夹具额外检查合法中插以及 range / interworking thunk。复用已知 Native/ThinLTO 结果承担基础对照。覆盖 V01–V06、V09、V11–V13。 |
| **P0 · A1/E0；E0/E1** | 用固定输入的 Temporal IRPGO fixture 经 `llvm-profdata order` 生成原始名单。A1→E0 仅接入名单；E0→E1 仅打开 CDSort，二者均关闭 BP。 | 保存原始 trace、合并后 profile 和生成名单的 hash。正向检查匹配/覆盖及残余，负向检查缺名、无可用 trace 和 non-Temporal 输入。E1 没有有效 residual 时保留 E0 结果。E2 是单独 E0→E2 唯一名修正，待有可信 TU/节绑定才加入。 |
| **P0 · A1/F0** | 同一份 Temporal profdata 直接传给 LLD，以 `--irpgo-profile=<file> --bp-startup-sort=function --bp-compression-sort=none` 选 startup BP；无显式名单，图为 none。 | 看正向位置和 BP 可见诊断，验无 profile/不兼容选项，以及显式名单覆盖 BP 的边界。断言已预登记的成员/序次。全量 BP membership 要求独立证据。E2/F0 后续仅作两种原生消费路径的端到端对照，E1/F0 因残余不同单列。覆盖 V10。 |
| 受控证据摘要 | — | — |

对照以固定源码里的 `lld/test/ELF/{symbol-ordering-file.s,symbol-ordering-file-cgprofile-conflicts.s,symbol-ordering-file-icf.s,cgprofile-rela.test,bp-section-orderer.s,arm-symbol-ordering-file.s}` 与 `lld/test/ELF/linkerscript/symbol-ordering-file.s` 为起点。上游 BP 原例为 AArch64，ARMv7l 对照应采用同架构最小对象和该真格式 trace。用 lit 中的正负例与手工可读的节布局锁预期。Outliner、MFS 需要对应架构的现成证据或小例。ARMv7l MFS flag 拒绝和 AArch64 MFS 分别验证。若某 V 项无绑定证据，单列未覆盖并按其是否为核心验收项决定通过与否。[Validator 用例](ORDERFILE_VALIDATOR_SPEC.md#最小测试矩阵) · [BP 正负向测试](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/test/ELF/bp-section-orderer.s#L6) · [ARM 布局测试](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/test/ELF/arm-symbol-ordering-file.s#L1)

## 控制变量、验收门禁与退出策略

- **冻结 R。** 对每个对照锁源码、目标 triple/ABI/Thumb 状态、工具包和 Clang/LLD/llvm-profdata SHA、编译配置及函数节、编译 PGO/AutoFDO/MLGO、ThinLTO 输入/缓存策略或同一固定 ET_REL、LTO 并行度、ICF/GC、Outliner/MFS、script、align、RELR、输入对象顺序。保留实际 response file 展开、profile 来源与原始哈希。布局 profile 与编译 profile 独立。需要改变 ICF/GC/LTO 的正确性小例另开 block，同一 A/B 只改该例预期变量。改编译 profile 则建 R′ 并重复原生基线。
- **G0-design / G0。** 确认来源、处置 P0 文档缺口、明确 argv 一致性和错误准入、取得所需权限。按展开后的最后生效选项判断 CDSort 与名单，核对 GN 可能附带的禁用参数。冻结 profile 完整性、匹配分母及页模型。E/F 使用同一训练 trace 集。L0 合成 trace 标识为 fixture。产品 temporal 另计 retained/total、trace 长度、截断、merge/版本及 phase 映射。
- **G1 correctness。** 已承诺的正负例全通过。可比 canonical 节和 ISD 内有序对无未解释反序，miss/重复保持可见。错误 Build ID、空名单、核心歧义阻断自动采用。map/ELF 地址与期望绑定。记录导出/版本、依赖、重定位/RELR、unwind、thunk/padding。若有 ABI/功能失败或核心未知，定位后复验该最小例。静态 v0 报告可保留未知项。产品 v1.2 的 95/90/80 分档和 phase 0 字节门限需校准。
- **ARM32 放行门禁。** A1→A2、B0→B1、E0→E1 都记录 `.text`、range 与 interworking thunk 数量及字节、padding、`.ARM.exidx` 和对应 relocation。分别报告相对 A1 的增量和各自配对增量；由后续评审在比较前冻结可接受上限。超限或原因未解释的候选不计作可晋升布局收益。刻意触发 thunk 的负例按 oracle 判正确性。该门禁源于 Chromium 对某些平台长跳转体积成本的注释，目标实测仍缺。
- **链接证据。** Phase 2.2 每次 L0 链接都保留 `-Map`、`--print-icf-sections`、`--print-gc-sections` 与 stdout/stderr。比较两边使用相同诊断开关，保留缺失告警。已捕获的折叠/删除可以直接归因。
- **G2–G5。** 产品候选需通过 G2 的目标 provenance、有效 profile 和最终布局归因。G3 的真实启动、.text RSS/PSS、fault、CPU 等由产品门禁另行验证。G4 决定刷新/回退和维护预算，G5 只在原生/外置方案的实证不足且有互补收益时重新评审源码方案。
- **失败与回退。** 工具身份不符或输入缺失时仍可归档已确证的离线结果。图/profile 无效时回到 A1 或已证实的原生/显式既有路径，隔离该对照并保留失败输入及 stderr。候选出现 ABI、布局或产品回归时恢复已批准的匹配 profile/基线参数。上一份不兼容时在目标关闭新布局。

[v1.2 门禁及回退](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L407) · [HQ 输入](WEBENGINE_DATA_REQUEST.md) · [开放问题](OPEN_ISSUES.md)

## Phase 2.2a 独立准入

ARMv7l A1/A2、B0/B1 已在固定工具与同对象下完成，本地 G0 通过。尺寸门禁、ICF/GC、独立跨 ISD 及 ARM32 thunk 控制通过。该范围已验收。[2.2a 验收](../phase2/PHASE2_2A_REPORT.md)

## Phase 2.2b 结果与 Phase 2.3 结项

已实测合成 indexed profile 作为同一对象的 A1/A2/E0/E1/F0 输入。按冻结预期验证符号匹配、共享节、残余 CDSort 与 BP startup。Phase 2.3 已完成静态汇总和 runtime 包归因，结项建议 `PASS_WITH_OPEN_ISSUES`。真实组件 G2、真机 G3 和 ARM32 Temporal 运行门禁保留。Phase 3 优先安排固定 AutoFDO 输入的真实 FFmpeg CDSort 对照，待独立批准。 [2.2b 验收](../phase2/PHASE2_2B_REPORT.md) · [Phase 2 结项](../phase2/PHASE2_FINAL_REPORT.md) · [Phase 3 计划](../phase2/PHASE3_EXECUTION_PLAN.md)
