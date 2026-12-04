# Joint G0 · Generation v0.3 草案

**G0 BLOCKED。** M6 原始输入校验已闭合，身份校验及正式启动仍待批准。 [准入报告](JOINT_ASSET_ADMISSION_REPORT.md)

| 门禁 | 当前状态 | 通过条件 |
| --- | --- | --- |
| 共享输入 | PASS | 固定共享提交和 SHA；C_E/C_A 各 10 轮 7 provider；C_U 70 份真实 profraw，三库 indexed profile 原字节重放。 |
| 共用 Release | PARTIAL | A-DEF 三库 ET_REL、响应、链接器、编译 Profile 和部署 ELF/Debug 已核验。提交同次产物的原 Map 或经独立批准的等价归属证据。禁止混用旧 E1 或 P1 对象。 |
| C_E/C_A 身份 | BLOCKED | 找回原 GBS ET_REL、Map 和 TU，或先通过独立评审的等价训练身份路线。对所有未解释及有歧义的身份保留原始证据并停止。 |
| C_U 身份 | BLOCKED | 提供 C_U 原 Map、完整 Temporal 名到 TU 的证据和内联／无独立定义排除证据；逐条绑定 A-DEF。 |
| 同输入因子 | PARTIAL | J3/J5 与 J4/J6 可按回执分别锁定相同原始进程序列、provider 和权重。锁定通过身份门禁的目标库投影、精确符号与排除表后，记录 Generator 前输入摘要和每臂两次生成哈希。Google 固定 `size_map=None`。J5/J6 辅助 Profile 仅 `TRACE_ONLY_SYNTHETIC`，仅允许 `llvm-profdata order` 消费；J7 使用真实 C_U profraw/profdata。 |
| LLD 策略 | PARTIAL | 锁定 A-DEF LLD、三份 argv 以及 `--symbol-ordering-file=<file>`。由双方签署各臂实际 CDSort 开关及其余固定链接参数，以诊断和最终 Map 核验生效。 |
| 联合评价 | PENDING | 由双方预先封存评价媒体及 SHA、Oracle、布局和功能门禁、执行顺序、主比较、统计规则、阈值及停止条件。正式链接、板测与统计由 AutoFDO 侧负责。 |

## CDSort 证据

A-DEF 的 avcodec、avformat、avutil 对象中，分别有 19、0、10 个对象携带 `.llvm.call-graph-profile`，总大小 1,216、0、400 字节。C_U 这三库均为零。封存 response 未显式设置 CDSort 或 BP；锁定 LLVM 22.1.8 的 ELF LLD 默认选择 `cdsort`。原链接中边是否可解析、存活并实际影响布局为 UNKNOWN。对象图存在、选项能力、联合各臂实际配置与生效分别记录。 [封存对象证据](ASSET_ADMISSION.json) · [LLD 默认与解析条件](../../../research/phase1/CGPROFILE_DATA_FLOW.md)

## 场景与 PMU

训练固定 BBB 720p 冷态 60 帧。正式评价按 M6 登记使用 ToS 720p 冷态单帧、Sintel 1080p 冷态 stream copy（原固定包数上限），以及对入选臂执行 M1 方法的 ToS 720p 稳态防回退。正式实验前锁定媒体、解码参数和 Oracle，并由双方确认适用于九臂矩阵的统计方案。 [M6 预登记 §3](https://github.com/lhmax2010/autofdo_bolt_agent/blob/f58bb869a6024fca5d92a901462e51fe119f8e5c/docs/workflow/m6/00_design_v0.2.2.md#31-场景)

固定 PMU_FACTS 显示 PLAT 驱动已注册，普通 UID 可打开用户态 cycles 和 task-clock，含内核态的默认范围返回 EACCES。事件打开时尚未启用计数，另一次 perf 退出 126 发生在工具执行阶段。后续须在同一获批板锁、内核／DT 身份、实际 harness UID 和用户态事件范围下验证可执行性，核查 cycles/instructions 计数及 time_enabled/time_running；I-cache/iTLB 逐项验证。无法计数时相应指标记 UNKNOWN 或 UNSUPPORTED，是否走 software-only 由联合方案预登记。本轮无设备操作。 [固定 PMU 事实](https://github.com/lhmax2010/autofdo_bolt_agent/blob/f58bb869a6024fca5d92a901462e51fe119f8e5c/docs/shared/orderfile_joint/PMU_FACTS.md)
