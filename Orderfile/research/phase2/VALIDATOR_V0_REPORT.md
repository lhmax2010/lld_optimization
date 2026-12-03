# Validator v0 整体验收及 Phase 2.1b 结项

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**验收建议 `PASS_WITH_OPEN_ISSUES`，仅覆盖离线 Validator v0。** 实现保留 v0a 接口和归档，通过 manifest 的可选 `extended` 启用 v0b。已实现带证据的 promotion/clone 关联、GC/ICF 输入阶段分类、Phase 0 字节加权覆盖及 CGProfile 输入和已确认链接图的分层统计。证据缺失一律保留 UNKNOWN。未在本轮执行新的编译、链接、板测、LLVM 源码修改或 BP Replay。[实现与契约](validator/README.md) · [v0a 验收](VALIDATOR_V0A_REPORT.md)

## 保留产物数据

- **Native、ThinLTO 和 promotion。** 复用 ELF、map、实际 argv、obj 和诊断。真实的 `leaf` 局部定义、模块哈希、后端 map row 和精确最终名共同证实 promotion。裸名的实际 missing 告警仍保留，未自动改写名单。无本模块或仅拼接 clone 名的输入保持 UNKNOWN。[身份取证](../../PUBLIC_ARCHIVE.md) · [promotion JSON](../../PUBLIC_ARCHIVE.md)
- **Phase 0 字节。** Native 和 ThinLTO 的真实函数范围配合派生 Phase 0 记录分别验证 16/16 B。ICF 两个名字共享的范围只计一次，两个不同地址函数的共享 input section 也只计一个排版单元。缺范围时不输出完整率。没有真实 WebEngine Phase 0 绑定数据。[Native 字节 TSV](../../PUBLIC_ARCHIVE.md) · [ICF 去重](../../PUBLIC_ARCHIVE.md) · [共享节](../../PUBLIC_ARCHIVE.md)
- **FFmpeg CGProfile。** 直接重读 SHA256 已核对的 8 个 ARM ELF 对象。解析 **89 条记录、178 条重定位、总权重 305**，其中 **12 条**连接同一原始对象的不同可执行节；最终动态符号表中 **31 条**的 callee 仍为 UND。没有完整统一的最终 linker、resolution 或 rank，实际 CDSort 生效保持 UNKNOWN。独立派生图验证 canonical 合并和过滤规则。[图 JSON](../../PUBLIC_ARCHIVE.md) · [原始图 TSV](../../PUBLIC_ARCHIVE.md) · [派生图](../../PUBLIC_ARCHIVE.md)
此项证据留在受控档案。

## 验收测试与可复现性

| 用例 | 离线结果 | 保留的边界 |
|---|---|---|
| V03 | 真实局部 promotion 通过，派生完整 inline、Phase 0 区间及共享节正反例通过。 | 真实 fully-inlined 原因未取证。 |
| V04 | 显式 GC 原始节关联、ICF alias、COMDAT/未抽取事件通过派生回归。真实最终 UND、ABS 可分辨。 | **BLOCKED**，缺带完整日志的实物 GC/COMDAT/归档配对链接。 |
| V06 | 派生 Outliner helper、MFS fragment 证据与无证据的前缀区分通过。 | **BLOCKED**，缺 ARM/AArch64 对照和 ARM32 MFS 拒绝原始回执。 |
| V07 | 真实 FFmpeg REL、派生越界重定位及 RELA/CREL 编解码断言通过。无节、损坏输入及仅 ThinLTO bitcode 独立报告。 | **BLOCKED**，缺真正 ThinLTO CGProfile backend 与留存 RELA/CREL 实物。 |
| V08 | 派生 canonical pair、GC/ICF、zero/self、跨输出与跨 ISD 通过。跨 ISD 可能进图，始终不作为跨域换位证据。 | **BLOCKED**，缺真实链接解析、实际图及 CDSort rank。 |
| V10 | 固定源码语义下的 BP 优先级、Orderfile 表层 rank 覆盖、缺 profile 与冲突参数通过派生检查。 | **BLOCKED**，缺同工具的时序 profile 实际 BP 链接。 |
| V12 | 保留 ELF 的 `.ARM.exidx` 可直接读取，派生小于/等于/大于 spacing、非执行区、range/interworking 约束通过。 | **BLOCKED**，缺真实前置 ISD 尺寸、分支重定位、state 与 thunk 对照。 |

此项证据留在受控档案。

## Phase 2.2a 准入建议

**CONDITIONAL GO，等待独立授权。** 建议先做 ARMv7l L0 的 A1/A2 与 B0/B1。冻结可人工核对的 `.cg_profile`、同一 R、实际链接参数和通过标准。保留两边的 map/ELF、GC/ICF、原始重定位、clang/ld 身份及缺失诊断。比较前由评审批准 `.text`、thunk 数量和字节限值；超限或归因不明时不晋升候选。E/F、BP Replay 和产品/设备按各自后续门禁。Phase 2.2a 尚未启动。[Phase 2 计划](../phase1/PHASE2_EXECUTION_PLAN.md) · [开放问题](../phase1/OPEN_ISSUES.md)
