# WP1.4 统一 Profile 工作流设计

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

本规格延续 v1.2 的采集契约、生成 v0 和刷新门禁。复用 Tizen M1 的 raw 留存、身份回执与独立消费检查，以及 AutoPGO 分包/架构的 best/last 组织。新增的是拟议的共享索引和离线分流，尚未实现。已用的转换、WGT/设备和构建流程继续由各目标维护者独立授权。[设计 v1.2 §5](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L213) · [设计 v1.2 §7](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L312) · [M1 转换及合并](../../PUBLIC_ARCHIVE.md) · [既有 AutoPGO 仓库约定](../../PUBLIC_ARCHIVE.md)

```mermaid
flowchart LR
    R["原始 perf.data、插桩记录、匹配 ELF"] --> M["不可变 manifest / run 索引"]
    M --> P["采样 PGO 转换与 Clang 消费"]
    M --> I["IR PGO 合并及可选 Temporal trace"]
    M --> B["匹配 pre-BOLT ELF 的布局数据"]
    M --> D["规范化 PC、真实 trace、独立质量报告"]
    D --> O["按目标 DSO 生成 Orderfile 候选"]
    O --> V["Validator 与候选刷新计划"]
    P --> V
    I --> V
    B --> V
```

## 输入与规范化

| 阶段 | 拟议的契约和失败处理 |
|---|---|
| 采集与封存 | 一次 run 一个不可变 manifest，记录 schema、run ID、设备/镜像/内核/perf、架构和 ABI（含 ARM/Thumb 模式）、目标源 revision、输入目标及构建配置、工作负载与场景版本、phase 定义、时钟及对齐证据。封存原始 perf.data 或原始 trace、event attrs（type/config、period/freq、sample_type、过滤条件）、映射/进程记录、每 run 丢样诊断、原文件 SHA256、目标及 debuginfo 的 SHA256 与 GNU Build ID。时钟、marker 或 loss 状态不明时保留 UNKNOWN 及原因。一个 profile 可引用多个 run；一次 run 不跨架构合并。 |
| 两种投影 | 从同 SHA 原件生成现有 profgen 兼容的 IP 投影及分析投影，后者保留 ns、原始 event/record、PID/TID、映射和生命周期、Build ID、精确 period 来源及 marker。记录 decoder/转换器的版本、命令和输入输出 SHA。含 branch/stack 的未来输入保留原件与独立投影，按能力检查选转换器。现有 M1 的无 TIME 文本可继续作为兼容输入。 |
| 地址解析 | 按 run 和进程实例重建 ASLR、动态库和 namespace 映射。fork 继承已知状态，exec/exit/PID 复用清理作用域。匹配用户态采样时间处的可执行映射与目标 Build ID。用 `file_offset = IP − map_start + pgoff`，再以唯一 file-backed executable PT_LOAD 得到 ELF VA。对 Thumb 规范化代码符号低位，保留模式与 `$a/$t/$d` 证据，遇 data 区或不明指令边界单列。AArch64 使用其自身 ELF 和地址格式。目录/同名目标、重叠 range 无可靠身份时转入未解析报告。 |
| 质量与保留 | 保存 raw / 解码 / 目标映射 / 符号范围 / DWARF 可用各层计数，含精确与歧义、PLT、外部 DSO、lost 记录和可证实的分母。明确 event 语义；跨 runs 只合并相同 workload/phase、可比事件和身份。独立轨道可以以同一业务 marker 分层，时钟不可关联时仅做各自 run 内相对分析。保留丢样和缺 marker 的可见性。 |

规范化记录在 v1.2 的原型字段上补充 `run_id, process_generation, pid, tid, timestamp_ns, clock_domain, phase_id, event_key, raw_period, period_source, map_id, dso_build_id, file_offset, elf_va, code_mode, function_identity, resolution, evidence_ref`。业务标记记录来源、同域校验和缺失原因。静态 section/TU identity 或跨构建映射由证据解出，缺失时保留 UNKNOWN。不同 ISD 或代码版本的同名条目不直接合并。检查可用 per-sample event 字段及 GNU Build ID 均依实际记录，不从通用配置推断。[能力矩阵](PROFILE_CAPABILITY_MATRIX.md) · [地址公式实证](../../PUBLIC_ARCHIVE.md) · [增强 reader 和精确映射](../../PUBLIC_ARCHIVE.md)

## 分流和布局证据

| 消费者 | 拟议的生成与验收 |
|---|---|
| Clang Sample PGO | ARM 的 IP-only 路径继续以实际获支持的 Tizen reader 为准，冻结转换和合并策略，归档 extbinary 及质量 JSON。以真实 Clang argv、profile remap/诊断、RPM 或对象核验 profile 消费。CGProfile 只当作编译器派生图，另核查 ELF 记录、linker provenance、可解析边、算法开关和最终布局。 |
| IR PGO / Temporal | 使用原来的 .profraw 和 LLVM 工具生成 .profdata，记录 IR 插桩身份、profile hash 和 -fprofile-use。若启用 Temporal，另存 traces 的 run/场景来源、是否截断、符号 ID、阶段归属和合并参数。可供 Offline BP 或 Link-time BP 使用的必须是确证的 temporal 输入。避免把采样 time/PC 编码成 synthetic IRPGO trace。 |
| BOLT | 以实际 PGO/LLD 链接完成且身份精确的 pre-BOLT ELF、relocs/符号为输入。仅在已知支持、来源可核的目标上处理真实分支或经验证的独立 basic-events/插桩 lane。记录 fdata 精确关联、BOLT 参数、函数重排开关、post-BOLT build ID 和最终 layout owner。分别对 pre/post ELF 做检查，避免将 relink 或基本块变化当作 Orderfile 归因。 |
| Orderfile | 每目标 DSO、架构、源版本和消费构建生成有 manifest 的候选。相位参考足够时优先 phase 0，再处理 phase 1。按同类 run 的首次观测、presence 和热度评分，代理邻接与真实调用边分开。以稳定 name+TU/section 身份打破 tie，记录配置及 seed。未映射或歧义单列，输出独立挑选报告。仅由目标的显式消费配置选择名单。 |
| Validator | 使用同构建展开 argv、map、ET_REL 或 ThinLTO backend 节、GC/ICF、配对 ELF/debuginfo 加准确 linker 语义。记录原始精确命中、唯一映射、生效 section、phase 字节覆盖、ISD 内实际逆序、thunk、padding 以及最终布局阶段，保留 missing 诊断。E/F 中的 PGOs、显式名单和残余 CDSort/BP 分别归因。受 O9/O10 限制，没逐节证据时把 BP membership 或残余顺序标 UNKNOWN。 |

[M1 消费回执](../../PUBLIC_ARCHIVE.md) · [CGProfile 证据](CGPROFILE_DATA_FLOW.md) · [原生 Temporal 消费差异](ALGORITHM_COMPARISON_MATRIX.md) · [历史 BOLT PGO 路径](../../PUBLIC_ARCHIVE.md) · [Validator 分类与门禁](ORDERFILE_VALIDATOR_SPEC.md#指标与门禁) · [BP 可恢复性](BP_REPLAY_FEASIBILITY.md)

## Profile Refresh

1. 冻结当前已批准 profile 与对应目标身份。候选引用原始 manifest 和 consumer-specific 产物，使用独立不可变目录。输入/配置/工具散列相同时复用结果，产物及报告完整校验后原子发布到候选目录。
2. 生成只读刷新计划。版本/架构/phase 变化触发重训评估。编译器、LLD、ThinLTO/ICF/PGO 或 BOLT 链路变化触发兼容性检查；常规提交检查唯一符号/节漂移和关键 phase 0 链路。单独记录 profile 超期、留出场景变化、丢样或时钟完整性降级。
3. 对候选运行静态门禁。v1.2 的 95%/90%/80% 是静态有效匹配率及 phase 0 字节覆盖的待校准分档。需并列原始分母、有效分母和样本覆盖。身份冲突、关键 phase 0 缺失、结果歧义或截断未能说明时停止自动晋升。尚无产物或实际质量分母时保留 UNKNOWN。
4. 预留真实验证和批准。取得授权后，在配对构建和已知阶段条件下确认留出场景、最终布局、ABI/功能和性能。晋升同时保留上一份通过对应兼容性校验的 profile，支持回退。如果先前 profile 的身份已经失效且没有新的合格版本，目标显式禁用该名单以保持原始布局路径。Profile store 的 best/last 引用与审批记录独立。

[v1.2 初始门禁及刷新](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md#L339) · [已知产物阻塞项](OPEN_ISSUES.md) · [离线 PoC 与拟议后续](SAMPLING_ORDERFILE_POC_SPEC.md)
