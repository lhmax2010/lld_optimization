# Unified Orderfile Workflow v0.1 设计

以已有 Phase 1–3.3c 为输入。工作流将采集事实、生成器排序及真实链接验证串在一起。CLI 复用 LLVM 22.1.8 的 llvm-profdata、Chromium 的 Clustering、现有 Validator v0、LLD CDSort 及已冻结 H1。训练与 Release 分开。 [CLI 与一键复验](workflow/README.md) · [PoC 报告](UNIFIED_WORKFLOW_POC_REPORT.md)

| 环节 | CLI / 复用范围 | 证据契约 |
|---|---|---|
| LLVM Temporal | `adapt-temporal` 读 `llvm-profdata show --binary-ids --temporal-profile-traces` 的记录 | 保留可见 Build ID、scenario/run、weight、完整 profile identity、分离 TU 与精确 linkage name、first-seen 顺序、独立业务 marker。 |
| Offset trace | `adapt-offsets` 接受本轮实际 Tizen v1 dump 及上游 ARM Chromium 十进制 offset 格式 | 强制匹配 instrumented ELF SHA/Build ID。Chromium 用 text anchor，Tizen 用零基 ET_DYN 的 link-time VA。按 Thumb-2 半开函数区间保留原 offset、原 phase、候选、精确/冲突/UNKNOWN。范围互叠时不猜 primary。 |
| 已有名单 | `adapt-orderfile` 导入精确 symbol rank，`strategy orderfile` 生成实际参数 | 原始采集、场景和阶段保持 UNKNOWN。可走 Validator 和目标链接，原始 rank 文件不能还原 trace。 |
| 同 trace 对照 | `matrix-inputs` 冻结共同 Release 精确名集合 | 分采集条目与每场景原始序，排除 marker、未绑定及歧义。保留各 lane、trace SHA 和覆盖分母。同一采集的两个生成器消费同一份投影。 |
| 排序生成 | `generate --backend llvm-bp\|chromium` | Offline BP 调用实际 merge/order。投影使用仅供排序的 Temporal trace carrier，带占位计数。Chromium 直接调用原版 `Clustering.ClusteredSymbolLists`。两条路径均验证输出为共同符号集合的排列。 |
| 链接布局 | `strategy baseline\|orderfile\|cdsort\|h1` | 显式区分控制、名单与 CDSort 开关。H1 仅使用原冻结 231 名与原 FFmpeg E1 Release。所有下游必须使用自己的目标输入锁。 |
| 归因和放行 | `validate` 委托 Validator v0，`release.py`、`report.py` 复用 ARM 审计和历史证据 | Validator 校验名称/参数。冻结 ET_REL、Map、ELF 验证实际顺序，收集静态页、固定图、体积、Thunk、ABI、Unwind、QEMU oracle。产品门禁另报。 |

记录中的 `business_phase` 由已登记 marker 推导。缺 marker 为 UNKNOWN。原始 Tizen phase 可全为 0，与业务首帧阶段分别保留。collector first-seen 是相对顺序，缺实际时间戳时不推断时延。phase 0 页统计固定原 158 个 Release 函数，当前共同名单实际覆盖其中 155。 [归一化证据](workflow/evidence/capture-semantics.json) · [冻结实验范围](workflow/evidence/g0.json)

公开工具及证据保留投影、版本/哈希、算法、报告。原内部 recorder 源码、SDK、raw dump、链接 ELF 和 Map 留在获准工作环境。产品路径使用显式 target 接入，架构、版本、符号身份或链接输入不匹配时回到已批准基线。 [Chromium 源码核查](GOOGLE_ORDERFILE_COMPARISON.md)
