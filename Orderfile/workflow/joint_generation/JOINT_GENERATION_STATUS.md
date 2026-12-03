# v0.3 联合准备状态

**准备验收 PASS_WITH_OPEN_ISSUES，真实 J3–J7 BLOCKED。** 完成固定 M6 源码审查、Trace/Manifest、Entry Adapter、Google 与 LLVM Offline BP、原生 Temporal 入口及三库精确绑定。当前只执行离线夹具和历史回归，v0.2 冻结结果未变。 [资产索引](SHARED_ASSET_INDEX.json) · [测试范围](README.md)

七项 `SYNTHETIC_TEST_FIXTURE` 测试通过。固定 M6 解析器、实际 LLVM 22.1.8、同输入 J3/J5 与 J4/J6、三库 J7 夹具、M6 TSV/JSONL 重放与诊断失败分支均已离线复核。v0.1 和 v0.2 的公开归档检查通过。

| 范围 | 当前状态 | 等待输入或决定 |
|---|---|---|
| J3/J5 | 夹具通过，真实 BLOCKED | 非 AutoFDO Entry 的完整逐进程序列及配置清单。 |
| J4/J6 | 夹具通过，真实 BLOCKED | AutoFDO Entry 的完整逐进程序列、编译 Profile 哈希及配置清单。 |
| J7 | 夹具通过，真实 BLOCKED | 三库 M6 Temporal 构建、原始 profraw/profdata 和每条 trace 的来源。夹具不能提供生产链路证明。 |
| Release 绑定 | 夹具通过，真实 BLOCKED | 共用 Release 与各采集配置的三库 ELF、Map、ET_REL、TU/内联证据及确切 LLD/CGProfile/CDSort 回执。 |
| 联合实验 | 等待联合 G0 与正式授权 | 锁定共同输入、语义、覆盖率、统计方案。AutoFDO 侧负责实际重链接、板测及统计。 |

没有生成真实 J3–J7 名单或采用历史名单替代。LLVM、AutoFDO 仓库及 v0.1/v0.2 工作流文件保持原样。 [共同准入清单](JOINT_POC_GENERATION_PLAN.md)
