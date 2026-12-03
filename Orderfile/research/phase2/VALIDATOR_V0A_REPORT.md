# Phase 2.1a Validator Core 验收报告

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**建议 `PASS_WITH_OPEN_ISSUES`，范围为 v0a 离线能力。** V01/V02/V05/V09/V11/V13 的离线断言均通过。真实归档 A/B、平台帮助回执和派生测试各有来源。Claude Review 的文档与 v0a 整改已归档。尚需真实 bundled payload 及产品布局证据。[Review Closure Matrix](REVIEW_CLOSURE_MATRIX.md) · [使用说明](validator/README.md)

## 验收结果

| 用例 | 证据与结果 |
|---|---|
| V01 | 既有 Native/ThinLTO A/B 从 `alpha,beta,gamma` 到 `gamma,beta,alpha`，两候选均有缺失告警。各 3 对 ISD 内可比 section，0 反序。空行、整行注释、行内 hash、重复诊断、4K/64K 边界另由派生输入覆盖。 |
| V02 | 既有 promotion A/B 的精确后缀和裸名缺失符合预期。FFmpeg 配对 debug 中同名 `STB_LOCAL` 有多个真实地址，保留歧义和 rank tie 语义。 |
| V05 | FFmpeg 实物同址别名留折叠来源 UNKNOWN。派生的 ICF 日志和 map 验证一个 canonical section 取最早 rank 与地址范围去重。缺同目标 ICF off/on 历史对照。 |
| V09 | 现存 argv、helper 原始帮助、派生命令证明默认值、显式覆盖、BP 分支和未展开输入的报告逻辑。当前输入无法实证实际 CDSort residual rank。 |
| V11 | 现存默认无脚本小夹具验证可推导的 ISD。派生分组验证跨 ISD 排除，现存 ET_REL 及最终 ELF 的 `.init/.fini` 排除。缺已捕获的双 ISD 实际链接。 |
| V13 | 配对 debug 的 Build ID 与 CRC 均复核。错配 debug、目标 Build ID、SHA256 和空名单阻断，只有 dynsym 时本地符号缺失保持 UNKNOWN。 |

**可复现性。** 14 份可输出 manifest 各使用独立 CLI 重放两次。原始 42 个 JSON、TSV、Markdown 文件全部逐字节一致，hash 清单归档。测试复制的日志、ISD 收据或参数只验证离线逻辑，未当作历史链接事件。[Markdown 结果](evidence/v0a/TEST_RESULTS.md) · [JSON 结果](evidence/v0a/test-results.json) · [TSV 结果](evidence/v0a/test-results.tsv) · [重放 SHA256](evidence/v0a/reproducibility.json)

此项证据留在受控档案。

此项证据留在受控档案。

## 已知限制与 v0b 准入

- 普通 map 没有 ISD/rank provenance。缺经验证的显式分组或无脚本推导前提就保留 UNKNOWN。当前精确匹配以最终符号表为视角，未出现的符号需原始输入和诊断才能归因。静态 4K/64K 指标基于 ELF 代码范围及 PT_LOAD。
- v0b 建议 **CONDITIONAL GO**，独立批准后先用可匹配的已有输入证据补 V03/V04/V06–V08/V10/V12，包括 promotion provenance、phase 字节覆盖、图记录/端点和 thunk 诊断。缺实际 backend/phase/图/重定位输入时保留 UNKNOWN。需要补建小夹具的项留到 2.2 的独立链接授权。真实产品 LTO remap 仍依赖 O2，G0/G1 的实验验收另行审阅。
- 本轮只执行外部 Python Validator、静态核对和平台只读帮助探测。未编译、重新链接、板测或修改 LLVM 源码，v0b 尚未实现。[后续计划](../phase1/PHASE2_EXECUTION_PLAN.md)
