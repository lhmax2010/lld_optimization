# v0.3 联合生成状态

**准备验收 PASS_WITH_OPEN_ISSUES。真实资产完整性 PASS，真实名单 BLOCKED，交付 0/15。** 以 Generation `88b9981575f0ac1a28301295c30bac574d59ed00` 和共享提交 `f58bb869a6024fca5d92a901462e51fe119f8e5c` 为准。20 份原始 Entry TSV 与 JSONL 逐条核对通过；70 份 C_U 原始 profraw 完成 Build ID 校验，三库真实 profdata merge 字节复现。 [资产准入报告](admission/JOINT_ASSET_ADMISSION_REPORT.md)

| 范围 | 当前状态 | 等待输入或决定 |
|---|---|---|
| J3/J5 · C_E | BLOCKED，0/6 | 原训练 ET_REL、Map、TU，或独立评审批准的训练身份替代证据；原 A-DEF Map。 |
| J4/J6 · C_A | BLOCKED，0/6 | 原训练 ET_REL、Map、TU，或独立评审批准的训练身份替代证据；原 A-DEF Map。 |
| J7 · C_U | BLOCKED，0/3 | C_U 和 A-DEF 原 Map、完整 Temporal 身份和排除证据；原生 Profile 已到账并核验。 |
| A-DEF | 部分通过 | 三库链接器、response、成员及 ELF/Debug 哈希通过；缺输入节到最终 ELF 的 Map 证明。 |
| Joint G0 | BLOCKED | 两组 Generator 共用身份投影锁、名单重复哈希、各臂实际 CDSort、双方联合门禁与授权。 |

公开归档保留可复算的诊断哈希、统计和阻断清单。v0.1/v0.2 冻结产物保持原样。 [Joint G0 草案](admission/JOINT_G0_DRAFT.md) · [名单交付清单](admission/ORDERFILE_DELIVERY_MANIFEST.tsv)
