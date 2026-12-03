# Phase 3 真实 ARMv7l 组件执行计划

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**准入建议 `CONDITIONAL GO`。** 第一目标选用已有 AutoFDO 路径的 ARMv7l Thumb-2 FFmpeg 8.0.1，先验证实际 CDSort，再决定是否进入设备 A/B。真实 Temporal Runtime 独立验收。Phase 3 的编译、链接、采集和设备操作均待单独授权。 [Phase 2 结项](PHASE2_FINAL_REPORT.md)

## 目标与输入

主目标为 `libavcodec.so.62.11.100`，`libavutil.so.60.8.100` 先作为已知同包消费的固定依赖和参考；如需评估 avutil，单独换该 DSO，另建对照。历史 既有先导实验 有可复用的样本转换、AppliedSamples、oracle、运行环境和结果档案。8 个留存 AFDO 对象的 89 条记录用于预查，最终图须由完整、身份匹配的对象集合和 linker 证据验证。实际所选 release 的链接模式和可排序节分母仍须在 G0 锁定。 [M1 证据](../../PUBLIC_ARCHIVE.md) · [FFmpeg 图](../../PUBLIC_ARCHIVE.md)

| 需要的数据 | 冻结内容和门禁 |
|---|---|
| FFmpeg 构建输入 | 源码修订/补丁、spec 和展开宏、repo 快照/RPM SHA、host 与 ARM 工具 hash/ABI、完整编译/链接 argv 和 response、输入顺序、archive 提取和脚本。已有完整 ET_REL 优先重用。若为 ThinLTO，固定 bitcode、后端配置/缓存、ICF/GC、线程，并比对实际 post-LTO 图和节粒度。全量输入/argv 缺失则 G0 BLOCKED，等可复现授权构建或交付归档。 |
| AutoFDO lineage | 保存已批准的 Raw/Build ID、转换工具 SHA/参数、加权/合并过程、用于编译的 sample profile SHA 与 AppliedSamples。既有先导实验 的已知 profile SHA 为 `bab0130ccf4b72952092cfbdcd0c19b820bb2e85cb7843d9ecff667225be8485`，在 provenance 一致且可复用时锁入新对照。 |
| 归因材料 | 原始及解析的对象图、两边 map、未 strip 或同 Build ID debuginfo、ICF/GC 日志、可见 ISD 拓扑、已知 live canonical edge、ARM relocation/branch state 和最终 ELF/RPM/build ID。记录权重、过滤、有效排序、地址变化和缺失告警。 |
| 场景及设备 | 固定训练、回归及独立 held-out 资产、SHA、解码 oracle 和启动 phase marker。L3 另需批准的板卡、部署、温控、perf、RSS/PSS 与恢复操作。 |
| Temporal 数据 | T0–T3 回执、真实单次 raw、命令和 hash、Build ID、场景/phase、线程与进程边界、merge 顺序、trace 长度及 retained/seen、丢失或截断情况、instrumented→release 名字或节的关联证据。缺失时只阻塞 E/F。 |

[历史训练和测试配置](../../PUBLIC_ARCHIVE.md) · [历史样本 profile](../../PUBLIC_ARCHIVE.md) · [Runtime 计划](ARM32_TEMPORAL_RUNTIME_GAP.md)

## 分阶段对照

`R_AFDO` 为固定使用同一 AutoFDO profile 的编译/链接输入。每个对照块冻结源码、函数节、ThinLTO/Outliner/MFS、ICF、GC、RELR、对齐、script、依赖、线程及链接输入顺序。如果当前生产使用不同的 linker，把生产状态单独存档；对照组内使用同一个已核验的 LLD 22.1.8。更换编译 profile 或 linker 单开实验块。 [设计说明](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L400) · [22.1.8 Writer 排序选择](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Writer.cpp#L1102-L1120)

显式候选通过 `--symbol-ordering-file=<orderfile>` 传给 LLD。F0 使用 `--bp-startup-sort=function --bp-compression-sort=none --irpgo-profile=<indexed>`，记录 `--verbose-bp-section-orderer` 的聚合诊断。命令形态取自已验证的 2.2b。 [E1 argv](../../PUBLIC_ARCHIVE.md) · [F0 argv](../../PUBLIC_ARCHIVE.md)

| 顺序 | 组别与有意变量 | 退出条件 |
|---|---|---|
| **3.1a · FFmpeg L2 主路径** | `R-A1` 固定 `R_AFDO`、`--call-graph-profile-sort=none`；`R-A2` 只切为 `cdsort`。两边均关闭显式名单及 BP，保留一致的 diagnostics。确认最后生效值。 | 同一对象图至少有一条解析至 live 不同可执行节、同 ISD、正权重的边；再核对最终地址、相邻关系或节序变化。若无有效边，记录 `N/A_NO_EFFECTIVE_GRAPH`；若有边但无实际位移，单列原因或 UNKNOWN。两种情形均保持基线，暂停 G3。 |
| **3.1b · FFmpeg L3** | 只将通过 3.1a 的 A1/A2 装配进匹配的设备对照，预试后锁定配对/交替顺序。用同一板、软件环境、场景文件和相同权限测量。 | 产品功能、ABI、实际布局和构建成本先过门禁。运行前有授权并冻结统计及回退阈值。无权限或无一致的部署身份则仅保留 L2。 |
| **3.2a · Temporal Runtime** | 按 T0–T3 使用匹配 ARM RPM、隔离 sysroot 和最小程序，确认实际 ARM 插桩、两种顺序 raw 落盘和解码。 | 真实 raw、两个首次访问序列及离线重复确定性齐备后，可申请 3.2b。运行失败时定位 RPM/ABI/runner，独立保留 3.1。 [T0–T3](ARM32_TEMPORAL_RUNTIME_GAP.md#最小-temporal-runtime-验证方案) |
| **3.2b · FFmpeg Temporal/BP L2** | 经批准产生同源码 instrumented training binary 和有标记的真实 trace。用固定的 `R_AFDO` release 输入和同一 indexed Temporal profile，对比其 A1/A2、E0（Offline 名单、none）、E1（同名单、CDSort）、F0（Native startup BP、graph none，compression BP 关闭）。E0−A1 测离线名单，E1−E0 测残余 CDSort，F0−A1 测 Native 路径。 | 核验 raw 合并、使用、版本、截断、匹配字节、共享节和最后布局。E0/F0 匹配及粒度各记录。拟评估编译期 IRPGO 时另建 `R_IRPGO`，采用匹配 indexed profile 和同块编译配置重新形成 A1/A2，单独估计编译级变化。产品 L3 仅接收通过 L2/G2 的候选。 |
| 受控证据摘要 | — | — |

## 放行、测量与回退

1. **G0/G1。** 冻结矩阵、argv 允许差异、预算、分母和正负例。确认 ELF 架构、EABI、导出/版本、NEEDED、重定位/RELR、unwind、加载器、解码帧数/格式/输出 hash 及运行功能。核心布局和 ABI 的未解释差异阻断。核对最后实际生效的选项，保留缺失名单、错误 profile 和歧义的明文诊断。
2. **G2。** 固定输入链接三次，记录 ELF/Map/诊断 hash、各次 wall 和 peak RSS。基于 Validator 和最终 ELF 统计 `.text`、padding、range/interworking thunk 数和字节、`.ARM.exidx`、ELF/RPM 及 4K/64K VA/file footprint。按组同时报对 A1 和配对基线的增量。建议首轮保守门禁为 `.text`、thunk 总数及字节无增长，新增或转换的 range/state 支路必须有解释。体积/资源额度在 G0 前冻结，例外先评审再跑。Phase 0 字节用共享区间并集去重，名单在相同 ISD 内无未解释反序。Temporal/BP 的覆盖最低线和 trace 完整性在输入冻结前登记，缺分母保持 UNKNOWN 并暂停该候选。原生 BP verbose aggregate 和实际节地址可用，逐节内部 membership 仍有独立限制。
此项证据留在受控档案。
4. **G4/回退。** 保留可复现输入与输出、原始数据、对照安装包、ABI/功能核验及恢复回执。基线为相同源的 `R-A1`，可关闭新增布局开关回退。部署失败则恢复原获准组件/镜像并核对 hash、Build ID、版本和功能。Profile 过期、匹配失败或超限时保持该目标基线，归档失效原因后重新冻结。生产放行另需目标负责人审批。

[v1.2 门禁、采样口径与回退原则](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L390) · [Phase 2 的 ARM32 门禁](../phase1/PHASE2_EXECUTION_PLAN.md#控制变量验收门禁与退出策略) · [开放问题](../phase1/OPEN_ISSUES.md)
