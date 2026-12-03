# Tizen LLVM Profile-Guided Code Layout Optimization

> 公开归档版。证据范围见[归档说明](PUBLIC_ARCHIVE.md)。
## 面向低内存 TV 的 Orderfile、AutoFDO 与 LLD 布局优化技术设计

**版本：** v1.0 / Design Draft　 **日期：** 2026-12-02
此项证据留在受控档案。
**当前授权建议：** 仅 Phase 1 静态调研；后续编译、板测及源码修改须独立批准。

## 0. 执行摘要

本项目不重复 WebEngine 团队的 Chromium Orderfile 移植，而是建立面向 Tizen 的通用 Profile-Guided Code Layout Optimization 能力。优先解决三个问题：现有 LLD 布局是否真实生效；LLVM 原生算法能否降低维护成本；能否利用现有 AutoFDO 采集数据生成适合低内存设备的启动布局。只有证实上游算法存在可量化不足，才开展 LLVM 源码级增强。

**三项核心建议**

1. P0：以 LLVM 22.1.8 为基线，建立可解释的 Orderfile 验证工具，确认 ThinLTO、ICF、Outliner 和 ARM Thunk 对实际布局的影响。
2. P0：对比 Chromium Orderfile、LLVM Temporal PGO、LLD Balanced Partitioning 和 Call Graph Sort；同时验证 AutoFDO 原始采样数据复用的可行性。
3. P1：以 ARM32 为重点，研究 page-aware、branch-range-aware 的混合排序；优先外部算法 PoC，证明价值后再考虑 LLD patch 和上游贡献。

**关键源码发现 [V3,V4,V5]：** LLVM 22.1.8 已具备 ELF Balanced Partitioning 实现。显式 Orderfile 优先于基础布局算法，未列出的 section 可继续使用基础排序。对于分支距离受限且足够大的可执行 section，LLD 可能将有序区插入未排序区中间以减少 range-extension thunk。因此，验收不能把“所有启动函数位于 .text 最前面”当作必要条件。

### 证据约定

- **[Vn]**：本次核对的公开源码或官方文档，编号见附录 A。仅证明上游行为，不证明 Tizen RPM 完全一致。
此项证据留在受控档案。
- **[A]**：假设、待验证判断、估算或待确认的本地配置。
- **[D]**：设计决策、候选接口、拟定实验与验收规则，不是已实现功能或已有测量。

本文未访问下游团队原始韩文文件、内部源码或设备，也未执行编译、板测、GitHub 写入。所有后续实验均为设计。

## 1. 背景与业务需求

低内存设备的应用启动可能受代码页局部性和存储访问影响。研究使用可核验的 ELF 布局和启动相位评价排序。

### 1.1 研究范围与非目标

此项证据留在受控档案。

### 1.2 团队边界

| 角色 | 拟承担职责 |
|---|---|
| WebEngine | 业务阶段定义、训练与留出场景、现有 profile/ELF、产品功能回归 |
| 工具链 | 上游源码核查、匹配验证、布局算法比较、采样复用、LLVM 原型 |
| 工具链维护者 | 协调 AutoFDO/PGO/BOLT 接口、审核产品构建与 patch 策略 |
| QA / Product | 实机测量条件、性能门禁、发布批准 |

## 2. 技术原理与架构

### 2.1 布局与内存模型

[V1] ELF 文件大小不变时，布局仍可通过缩小访问代码页集合改善启动；同页内的未用代码也会随页驻留。假设 A/B/C 为启动函数，其余为冷函数：

```text
Default:  [ A | cold ][ B | cold ][ C | cold ]  → 3 pages
Ordered:  [ A | B    ][ C | cold ][ cold ... ] → 2 pages
```

[D] 对 ELF 的 executable PT_LOAD，令 P 为设备页大小，f 为函数文件偏移，s 为代码范围长度。静态页集合使用 floor(f/P) 到 floor((f+s-1)/P) 的并集。不同 DSO 以文件身份和页编号区分；Thumb 函数地址应按 ABI 清除状态位后再映射。以 PT_LOAD 的 p_vaddr / p_offset 转换地址，不能简单将虚拟地址当文件偏移。此模型仅是“完整函数覆盖页”估算，不等于实际访问、RSS 或 fault 数；有 PC 级 trace 时另算实际触及页。

### 2.2 目标工作流

```mermaid
flowchart TD
  A[Workload and binary manifest] --> B[Instrumentation: entry / temporal IRPGO]
  A --> C[Sampling: perf raw events]
  B --> D[Temporal traces]
  C --> E[AutoFDO converter]
  C --> F[Temporal sample extractor]
  D --> G[Layout generator / native BP]
  F --> G
  E --> H[Clang + LTO + MLGO]
  H --> I[LLD]
  G --> I
  I --> J[ARM32 final ELF]
  I --> K[AArch64 ELF]
  K --> L[Optional BOLT]
  J --> M[Final layout validation]
  K --> M
  L --> M
  M --> N[CI gate / refresh / rollback]
```

[D] 同一采集工作流可派生多个 profile，但不保证同一个 workload 能兼顾所有目标。启动专用 trace 与稳态 AutoFDO 数据应分别标记、独立加权；禁止将普通聚合 sample profile 当作完整入口时序。

## 3. Clang / LLD 正确性与兼容性

### 3.1 Function sections 和实际参数

[V3] LLD 排序对象是 InputSection，不能任意移动同一不可拆 section 中的函数。`-ffunction-sections` 是常见的实现手段，不是 LLD 解析 Orderfile 的硬性前提；LTO 后端可能以其他方式生成独立 section。

[A] Tizen 默认是否启用该参数未知。Phase 1 收集 RPM spec、宏、GN args、实际 response file、LTO 后端配置；以代表性目标文件和 link map 判断实际粒度，而不是仅检查宏。记录平台 Clang/LLD 版本、目标 triple、-mthumb、PIE/PIC、strip、LTO、GC、ICF、outliner、linker script。

### 3.2 ThinLTO 与符号匹配

[V3] LLVM 22.1.8 `buildSectionOrder` 通过 `sym.getName()` 精确查找列表，并遍历全局与本地符号；同一 section 取最优排序优先级。未找到符号可产生 warning；找到符号不等于拥有可排序的 live code section。

[A] ThinLTO promotion/renaming、internalization、inlining、clone、dead stripping 可能使训练符号与最终对象不一致。Internalization 本身不必然失配，因为 LLD 也遍历本地符号。`.llvm.<hash>` 不应无条件剥除：不同 TU 的静态同名函数可能冲突。

[D] 关联链：训练 ELF offset → 符号及 TU 身份 → LTO 后对象 → live input section → ICF 代表 section → 最终 ELF range。优先 exact match；只有唯一且有来源证据时允许归一化映射。重复本地符号、无法辨别别名、缺少中间证据一律标记 ambiguous/unknown，不伪造匹配。

### 3.3 排序优先级与 ARM 特殊行为

[V3] LLVM 22.1.8 Writer.cpp `buildSectionOrder`：启用 BP 时先计算 BP；否则有 call graph 时计算 call-graph order；再叠加显式 orderfile 优先级。`sortISDBySectionOrder` 在受限分支目标、大 section 条件下选取中间插入点。排序受 InputSectionDescription 与后续特殊排序规则限制，`.init`、`.fini` 不排序。不能假定 BP 与 call graph 同时启用会混合优化。

[D] 验证按可排序区间计算相对顺序，记录实际 ordered region 起止位置、未排序前缀/后缀和 thunk；不要求全 ELF 绝对地址单调覆盖所有列表项。

### 3.4 交互与回归风险

| 机制 | 判断 / 待验证行为 | 验证产物 |
|---|---|---|
| ICF | [A] 多符号可共享地址，匹配计数与唯一布局单元需分离；检查代表 section 和排序优先级 | ICF log、map、ELF aliases |
| MachineOutliner | [A] 新 helper 可能未出现在训练列表，导致额外跨区访问；核查 ARM 后端是否启用 | helper 列表、反汇编、调用关系 |
| GC / inlining | [A] 原函数可能消失；不能把所有缺失都判为失配或自动豁免 | GC log、LTO 证据 |
| RELR | [A] 布局变化可能改变重定位目标地址及压缩效果，未必有显著影响 | .relr.dyn bytes、动态标签、loader 回归 |
| BOLT | [V6,D] 后链接优化可重排函数；最终布局以 BOLT 后 ELF 为准 | pre/post ELF、布局 diff |
| ARM Thunk / unwind | [V3,A] 有序区位置影响分支距离；必须核查实际 thunk、.ARM.exidx、unwind 和 Thumb interworking | map、relocations、unwind、功能测试 |
| Linker script / COMDAT | [V3,A] 排序范围受约束；特殊 section 不可任意移动 | script、section groups、最终 map |

### 3.5 候选基础命令（未来执行，当前未运行）

```bash
ld.lld --version
ld.lld --help | grep -E 'symbol-ordering|call-graph|bp-startup|irpgo'
clang++ -Os -ffunction-sections -fuse-ld=lld \
  -Wl,--symbol-ordering-file=startup.order -Wl,-Map=ordered.map \
  test.cpp -o ordered
llvm-nm -n --defined-only ordered
llvm-readelf -SW -sW -lW ordered
```

[D] 验证构建不使用 `--no-warn-symbol-ordering`；`--verbose` 不视为完整匹配报告。保留 stderr、link map 和 unstripped ELF；发布构建可另行控制警告，但门禁不能被抑制选项绕过。测试应与同参数 baseline 比较。

## 4. 候选算法与决策矩阵

| 方案 | 优化目标 | 采集 / 构建成本（估计） | 维护成本（估计） | 选择理由 |
|---|---|---|---|---|
| Chromium entry orderfile [V1] | 启动、代码页 | 独立插桩构建及训练；中高 | 中高 | 下游基线须核对目标证据 |
| LLD call graph sort [V3] | 调用邻近、稳态 | 若已有有效 call graph 则低 | 低 | 验证现有 AutoFDO 能否提供边权 |
| Temporal IRPGO + profdata order [V2] | 首次访问、启动 | IRPGO 插桩；中 | 中 | 原生生成符号列表，可审计 |
| LLD BP startup [V2,V4,V5] | 启动布局 | Temporal IRPGO；中 | 中 | 原生 LLD 直接读 profile |
| Sampling-derived orderfile [D] | 启动近似时序 | 可复用原始采样；中 | 中 | 避免独立插桩，但可能漏短函数 |
| BOLT HFSort/CDSort [V6,A] | 后链接热点局部性 | 额外采样、重写；中高 | 中高 | AArch64 对照；ARM32 无上游支持 |

### 4.1 LLVM 原生 Temporal PGO

[V2] Clang 文档支持 IRPGO temporal 扩展、`llvm-profdata order` 生成 Orderfile，以及 LLD 直接读 temporal profile。首次调用时序不等同于全量函数调用轨迹。

```bash
# 示例，实际须使用相同的 target/sysroot/build flags
clang++ -O2 -fprofile-generate -ftemporal-profile code.cc -o train
# 运行批准场景后收集 profraw
llvm-profdata merge -o code.profdata profiles/*.profraw
llvm-profdata order code.profdata -o code.orderfile
clang++ -O2 -fprofile-use=code.profdata -ffunction-sections -fuse-ld=lld \
  -Wl,--symbol-ordering-file=code.orderfile code.cc -o release
# 替代布局路径（不叠加显式 orderfile 做首轮对照）
clang++ -O2 -fprofile-use=code.profdata -ffunction-sections -fuse-ld=lld \
  -Wl,--irpgo-profile=code.profdata,--bp-startup-sort=function code.cc -o release_bp
```

[A] Tizen compiler-rt profile runtime 支持、DSO profile 刷出、多进程合并、ARM32 资源开销、版本兼容性均需验证。固定相同的 IRPGO profile 才能分离 layout 与编译优化收益。

### 4.2 Balanced Partitioning 源码调研

[V4] 2025-02-02 上游提交 0154dce8… 增加 ELF BP 参数。该提交属于 LLVM 21 开发时期；LLVM 22.1.8 标签已有相关实现 [V3,V5]，实际 Tizen RPM 待核对。`BPSectionOrderer.cpp` 过滤空、dead、ICF folded 等 section，并使用 root symbol 映射；它与显式 Orderfile 的精确匹配路径不同。

[D] 重点阅读 `lld/Common/BPSectionOrdererBase.inc`、`llvm/Support/BalancedPartitioning.h` 等候选路径（以实际 tag 文件清单确认）。分析 trace 权重、section size、root symbol 碰撞、分区目标、稳定性、时间复杂度；区分 startup sort 与 compression sort，后者不能直接等同 RSS 优化。`--verbose-bp-section-orderer` 用于诊断但仍需要独立验证最终页布局。

### 4.3 Call Graph Sort / AutoFDO

[A] `.llvm.call-graph-profile` 是否产生有效数据，取决于 PGO/SamplePGO 版本、后端及 LTO 配置。需检查 section、relocations 和边权，而非只检查 `--call-graph-profile-sort`。普通 call graph 侧重调用权重，不一定能恢复时间阶段信息。

[D] 对照默认排序时先查明默认是否已启用 call graph sort；若有数据，明确设定 on/off，避免把默认与显式开启相同算法误认为两组独立实验。

## 5. AutoFDO 与启动布局统一采集设计

### 5.1 输入契约

[D] 保留原始 perf.data、采样配置（event/frequency/clock）、丢样统计、MMAP/MMAP2、PID/TID 生命周期、Build ID、ELF/debug 文件、启动 phase markers、场景标签和设备配置。输入 ELF 必须与采集 Build ID 匹配；另存 SHA256、源码 commit、工具链版本。禁止仅凭 SO basename 解析不同构建的地址。

候选标准化记录：

```json
{"schema":1,"run_id":"example","phase":"launch","ts_ns":123456,
 "pid":10,"tid":11,"dso_build_id":"example","file_offset":4096,
 "symbol":"_Z7examplev","weight":1,"resolution":"exact"}
```

[D] 示例为虚构格式，不是采集结果。按每次运行独立解析映射，处理 ASLR、fork/exec、线程、动态加载及地址复用；只将可证明归属的用户态代码映射到目标 DSO。时钟不一致时不得强行全局排序。

### 5.2 生成算法 v0

[D] 每个 DSO 独立排序；Phase 0/1 各自生成访问集合及首次观测 rank。对每次运行去重首次观测，计算出现概率、归一化 rank、样本热度；同一线程短窗口内的邻近函数形成加权边。跨运行按场景权重合并；将 phase 0 高覆盖函数优先，phase 1 和稳态边作为次级目标。对无边或等权节点采用稳定 tie-break（symbol + TU identity）。保存算法参数与 seed。

```text
resolve(raw_events, binary_manifest)
for each run, phase, dso:
    first_seen = deduplicate_by_resolved_function(events)
    update_presence_and_rank(first_seen)
    update_temporal_edges(events, same_thread_window)
cluster = deterministic_cluster(edges, section_sizes)
order = prioritize_phase0_then_phase1(cluster)
emit(order, provenance, unresolved_report)
```

[D] v0 先做 first-seen 排序、frequency 排序、简单聚类三种基准，不直接引入复杂 LLD 修改。以同场景入口插桩作为参考，计算采样 coverage/precision、首次观测 rank 的一致性、理论页成本；该参考也是插桩版本，需承认其扰动及 release 映射误差。

### 5.3 ARM32 / AArch64 限制

| 项目 | ARMv7l Thumb-2 | AArch64 |
|---|---|---|
| PC sampling [A] | PMU/内核事件能力需核对，处理 Thumb 地址状态与混合 ARM/Thumb | 同样依赖 PMU/内核，处理用户态映射与符号 |
| Call chain [A] | frame pointer、unwind/DWARF、栈采集及 Thumb unwind 可能限制 | frame pointer/DWARF 可用性需实测，不能默认完整 |
| 短函数首次访问 [A] | 普通采样可能遗漏 | 同样可能遗漏 |
| ETM / SPE [A] | ETM 取决于 SoC/驱动；不假设可用 | ETM/SPE 依赖具体 SoC、内核和工具；SPE 不等同完整 trace |
| BOLT [V6] | 上游 README 未列 ARM32 | 上游支持 AArch64 ELF；具体产品 SO 仍需验证 |

[D] 若 PMU cycles/instructions 不可用，优先确认软件事件采样可用性；不能把不同事件产生的 profile 当等价数据。用多次启动、不同频率和重复性分析确定 coverage 上限；有明显缺口时保留入口插桩作为正式启动布局来源。

## 6. LLVM 深度优化设计（候选创新方向）

### 6.1 Page-aware / phase-aware 布局

[D] 定义候选目标函数（不是上游现有公式）：

```text
J(L) = alpha * normalized_startup_pages(L)
     + beta  * normalized_hot_edge_cost(L)
     + gamma * normalized_predicted_thunk_bytes(L)
     + delta * normalized_padding_bytes(L)
```

`startup_pages` 按场景、时间阶段和文件身份统计页并集，可加权 phase 0；`hot_edge_cost` 可用调用边权重乘归一化地址距离或跨页指示；thunk 项基于真实 relocation 类型、预计距离和目标约束，仅作为预测；padding 按 section alignment 估计。各项归一化到固定 baseline，零基线需采用明确定义的尺度；权重通过训练集确定，留出集只验证不调参。

[D] 先评估原生 BP 是否已解决主要页成本。外部原型：以 section size、alignment、relocations、phase trace 构造模拟布局；比较 first-seen、Chromium、BP、greedy packing、局部交换。避免盲目按页强制对齐，因为会增加 padding；对大型跨页函数不假设仅入口页被访问。仅当离线模型改善且最终 relink、实机均复现，才提议 LLD 集成。

### 6.2 Thumb-2 branch-range-aware 布局

[V3] 上游已经在适当条件下采用中间插入策略，以降低进入/离开 ordered region 的 thunk 压力。不能将该策略作为新的发明。

[D] 候选研究：针对 relocation 边构建 branch-distance cost；识别跨热冷区高频调用边、不同 branch 类型、PLT/veneer/interworking 约束。比较默认中间插入、前置（仅受控实验）、分区布局及考虑边权的局部调整。最终以实际链接后 thunk count/bytes、padding、.text size、运行时性能为准，模型不代替 LLD relocation/relaxation。

### 6.3 LTO-aware matching / diagnostics

[D] 优先独立 validator，不修改 LLD。若最终 ELF、map、LTO artifact 无法解释关键失配，则考虑增加结构化诊断（候选 `--symbol-ordering-report=<path>`，非现有选项）。报告应描述 exact/present/orderable/selected、冲突、合并、最终排序区间，区分语义匹配与布局优先级；不默认修改匹配语义。候选 patch 必须提供 lit 测试、性能开销评估和可关闭接口。

### 6.4 Hybrid 布局与最终所有权

[D] IRPGO 或 AutoFDO 优先控制编译器热点决策；LLD 控制 ARM32 最终函数布局。IRPGO 与 SamplePGO 是否可在同一编译命令混用须单独审查，不作为默认方案；两类 profile 可以在同一工作流用于不同任务。

| 目标 | 编译阶段 | 最终布局所有者 |
|---|---|---|
| ARM32 | PGO 或 AutoFDO + LTO/MLGO（按已验证组合） | LLD |
| AArch64 无 BOLT | 同上 | LLD |
| AArch64 BOLT 实验 | 同上，保留 BOLT 所需符号/relocs | BOLT 若启用函数重排；否则验证原布局保留程度 |

[V6,A] BOLT 需要满足输入 ELF、符号、重定位及平台条件；HFSort/CDSort 具体选项及版本应由本地 `llvm-bolt --help` 与源码确认。不假定禁用函数重排即可保证所有地址与页集合不变（basic block 重排仍可能改变大小）。首轮比较 LLD-only、BOLT-only、LLD+BOLT 不重排、LLD+BOLT 重排四条独立路径。

## 7. Validator 与 CI Skill 详细设计

### 7.1 模块与目录（拟议）

```text
orderfile-skill/
  SKILL.md
  schemas/{manifest,report,policy}.json
  src/{collect,resolve,generate,validate,compare,refresh}/
  algorithms/{first_seen,frequency,cluster,page_aware}/
  tests/{unit,fixtures,lit,regression}/
  artifacts/<target>/<arch>/<run-id>/
  docs/{design,protocol,acceptance}/
```

[D] CLI 设计：`inspect --manifest ...` 只读；`generate --profile ... --algorithm ...` 离线；`validate --order ... --elf ... --map ...` 离线；`compare --baseline ... --candidate ...`；`refresh --plan-only` 默认仅输出计划。采集、编译、部署必须另行授权。输出可复现、原子写入，禁止覆盖正式 profile；证据路径限制在指定 workspace，输入校验 hash，防止相对路径逃逸。

### 7.2 匹配指标与数据模型

[D] 定义 N 为原始列表去重后条目数（保留重复计数）；M 为最终链接可证实存在的精确匹配条目；O 为可证实映射至 live executable 排序单元的条目（包括有证据的映射）；U 为无法解释的条目。定义 raw exact rate=M/N、effective rate=O/N、unresolved rate=U/N；分别按条目、唯一 section、phase 0 权重报告。N=0 时判无有效 profile，不计算百分比。不能把所有 eliminated 项从分母去除；若需要 eligible rate，须另外报告经证据确认的分母及剔除原因。

[D] 每条记录包含 input_symbol、source_identity、phase、weight、status、matched_symbol、section_id、ICF representative、final range、evidence path。状态区分 exact-orderable、verified-renamed、folded、eliminated-proven、present-not-orderable、ambiguous、missing、unknown；folded 和 renamed 是否计入 O 由是否有有效 live section 决定。多对一合并后另算 unique section coverage，防止虚高。

[D] Order compliance：在相同可排序区间内对唯一 section 计算成对逆序比例（用 O(n log n) 算法）；相同地址的 alias 不计逆序；报告跨区间不可比较数量及实际 ordered span。页数、热代码 density、thunk bytes、padding、.text size、RELR bytes 单列，不用单一分数掩盖回退。

### 7.3 初始门禁与刷新

[D] 建议初始阈值（不是行业标准）：effective rate ≥95% 进入下一验证；90–95% 告警并人工评审；80–90% 重新训练建议且不得自动发布；<80% 阻断复用。先用真实基线校准，避免合理的 inlining/GC 触发误判。关键 phase 0 函数缺失、Build ID 错配、ABI/功能回归、不可解释的布局失败直接阻断，不因高匹配率豁免。性能验收独立于静态匹配率。

[D] 触发重新生成：major version、架构、业务阶段定义变化；LLVM/LTO/MLGO/PGO 策略变化触发兼容性检查；普通 commit 更新检查 symbol drift；阈值下降、留出场景回退、profile 超期触发 refresh。Google 的 CI 有 PGO 与 orderfile 关联的先例 [V1]；Tizen 不应直接照搬 Android bot。

[D] Profile manifest 记录 source commit、binary SHA256/Build ID、compiler/linker build、flags hash、architecture、DSO identity、scenario version、profile SHA256、algorithm version、timestamp、validation result。刷新流程：冻结基线→计划→批准采集→生成候选→静态门禁→实机验收→批准晋升→保留上一版本以便 rollback。任何失败维持已批准基线或显式禁用布局，不自动发布未知候选。

## 8. 验证方案与实验矩阵（后续批准后执行）

### 8.1 分层实验设计

[D] L0 为人工可检查小型 ELF：普通函数、静态同名函数、weak/COMDAT、LTO promotion、GC、ICF alias、outliner、ARM/Thumb 混合调用、长距离分支、unwind、linker script、RELR。每个 case 至少包含正向和负向输入；不需要 WebEngine 全量编译即可发现匹配和排序问题。

此项证据留在受控档案。

L2 为固定编译配置的布局对比；L3 为整机功能、启动、内存和稳态验证。所有产物先冻结版本和构建命令；跨架构结果分开评估。

| Group | Compiler profile / flags | Layout | 目的 |
|---|---|---|---|
| A0 | 固定产品配置 | 实际产品默认 | 真实产品基线 |
| A1 | 与 A0 一致 | 明确禁用 profile sort（若支持） | 隔离默认排序影响 |
| B | 与 A0 一致 | Chromium orderfile | 复现报告思路 |
| C | 与 A0 一致，确认有效 call graph | Call graph sort | 调用邻近 |
| D | 固定 temporal IRPGO 配置 | 无显式布局 | Temporal 系列编译基线 |
| E | 与 D 一致 | profdata order | LLVM 原生文本布局 |
| F | 与 D 一致 | BP startup | LLVM 原生直接布局 |
| G | 固定 AutoFDO 配置 | 默认 | Sampling 系列编译基线 |
| H | 与 G 一致 | sampling orderfile | 采样复用价值 |
| I | 与 G 一致 | Chromium orderfile（兼容后） | 比较布局来源 |
| J | 与 G 一致 | hybrid page/thunk-aware | 新算法价值 |
| K | AArch64 固定配置 | BOLT only / LLD+BOLT 各子组 | 最终布局所有权 |

[D] A0 与不同编译 profile 的组不能直接归因于 Orderfile；E/F 对 D、H/I/J 对 G 单独比较。若 A1 与 A0 等价则合并。若无法产生有效 call graph 则 C 标记 NOT_APPLICABLE，不制造对照数据。优先选用最少组数回答关键问题，再扩展全矩阵。

### 8.2 Workload 与测量控制

此项证据留在受控档案。

[D] ABBA 只是控制时间漂移的一种次序设计，不自动保证显著性。建议先做 pilot 估计方差，再冻结重复次数和最小有意义收益；可使用平衡的 ABBA/BAAB block。按独立启动或 block 为统计单位，保存逐次原始数据、median、IQR、配对差及置信区间；不把同一次启动的高频采样点当独立样本。预先定义异常剔除规则，保留失败样本和原因。网络测试尽量固定资源或记录网络差异。

### 8.3 指标与采集口径

| 类别 | P0 指标 | 补充指标及注意事项 |
|---|---|---|
| 启动 | phase latency、可交互时间 | cold/warm 分开，记录 marker |
| 受控证据摘要 | — | — |
| 分页 | major/minor fault delta | 进程树口径固定；fault 不等于唯一代码页或存储 I/O 次数 |
| 布局 | actual order compliance、static code pages | PC trace / resident page 证据可用时独立报告 |
| 稳态 | 页面交互、渲染、视频场景 | cycles/instructions、I-cache/iTLB 仅在 PMU 支持且事件可靠时使用 |
| 二进制 | .text、ELF filesize、thunk count/bytes | padding、.ARM.exidx、RELR、RPM 大小 |
| 构建 | link wall time、peak RSS | profile 采集与生成时间、全量构建成本独立记录 |
| 正确性 | ABI/export、loader、功能回归 | 崩溃、异常栈、unwind、动态加载、视频/网页功能 |

此项证据留在受控档案。

### 8.4 Gate 与成功标准

| Gate | 条件（拟定，非已达成） |
|---|---|
| G0 Static readiness | 上游与 Tizen 配置差异明确；输入清单、权限、未决问题已登记 |
| G1 Correctness | L0 正/负向测试通过；无未解释 ABI/功能错误；能够解释核心布局优先级 |
| G2 Evidence quality | 数据来源、Build ID、profile/ELF 映射、原始日志完整；关键匹配问题已解释 |
| G3 Performance | 预先批准的启动及内存目标达成；留出场景和稳态无不可接受回退 |
| G4 Engineering | 生成可复现、刷新/回滚可用；维护和构建开销符合团队预算 |
| G5 LLVM patch | 相较原生算法存在可复现增益；测试、源码 review、兼容性与维护评估通过 |

此项证据留在受控档案。

## 9. 风险、约束与回退

| 风险 | 影响 | 缓解 / 退出条件 |
|---|---|---|
| 采样漏掉短初始化函数 | 启动排序失真 | 与入口 trace 比较；覆盖不足保留插桩 |
| ThinLTO 名称漂移或同名冲突 | 静默失配或错误映射 | 证据映射、歧义隔离、门禁 |
| 训练过拟合 | 未训练应用退化 | 固定留出集、跨设备验证、独立 phase 权重 |
| ARM 长跳转 / padding | 代码增大、性能下降 | 真实 link 后统计、回退至上游布局 |
| PGO 与 BOLT 二次布局 | 启动局部性被破坏 | 明确最终所有权，最终 ELF 再验收 |
| Profile runtime 不适配 | Temporal 方案不可用 | 先核查 runtime；继续 Chromium 或 sampling 路线 |
| 观测偏差 | 内存/耗时收益不可归因 | 同编译参数、同设备、控制环境、记录原始数据 |
| 维护成本过高 | 产品节奏受影响 | 原生算法优先；自动刷新、版本清单、可禁用 |
| 数据安全 | 内部符号、profile、日志泄露 | 内部 workspace 与授权存储，不默认公开上传 |
| GCC 产品兼容性 | 非 LLD 构建无法直接套用 | 独立调研 GCC + 链接器；不纳入 LLVM 首期验收 |

[D] 所有增强默认 opt-in；保留原产品布局选项和上一批准 profile；任何 gate 失败不晋升。LLVM patch 单独分支管理，不触碰 HQ/release 分支。若原生 BP 已满足目标，应停止自研复杂算法，转向自动化与验证工具。

## 10. 实施阶段、工作量与交付物

以下是人力投入预估 [A]，不是实际工期；依赖现有 WebEngine 产物、平台权限、设备和团队批准。

| Phase | 工作内容 | 预估 | 退出交付 |
|---|---|---:|---|
| 1 | 静态源码、版本、配置、数据需求调查 | 3–5 人日 | 源码行级 evidence matrix、设计评审、G0 |
| 2 | 小型 ELF / lit 正确性验证，validator v0 | 3–5 人日 | L0 fixtures、测试报告、G1 |
| 3 | 现有 WebEngine 产物静态分析、原生算法基线 | 5–10 人日 | 匹配/页/布局报告、G2；实机另授权 |
| 4 | AutoFDO sampling orderfile PoC | 10–15 人日 | profile adapter、算法基线、覆盖率分析 |
| 5 | Page-aware / ARM thunk-aware 原型及必要 LLVM patch | 15–30 人日 | 算法评估、可选 patch、G3/G5 |
| 6 | CI refresh、产品化与其他 ELF 扩展 | 10–15 人日 | Skill、policy、验收与回退说明、G4 |

[D] Phase 1 可立即进行 paper review；Phase 2/3 有独立输入要求，Phase 4 依赖原始采样能力，Phase 5 必须经过 go/no-go 决策。按单人串行粗略合计 46–80 人日，未计设备排队及完整产品验证时间；部分工作可并行。不得将该估算视为已批准项目计划。

### 10.1 Phase 1 工作包（当前建议批准范围）

| WP | 任务 | 预计人日 | 交付证据 |
|---|---|---:|---|
| 1.1 | 冻结 LLVM tag / Tizen patch、默认 flags、WebEngine GN | 0.5–1 | 版本和配置矩阵 |
| 1.2 | Clang/LTO/LLD matching、ICF、Outliner、ARM thunk | 1–1.5 | 源码路径、函数、行号和因果链 |
| 1.3 | BP/CallGraph/Temporal PGO/BOLT 算法比较 | 0.5–1 | 能力和优先级矩阵 |
| 1.4 | AutoFDO 采集格式与 ARM 支持调查 | 0.5–1 | 输入契约、缺口分析 |
| 1.5 | 汇总、数据请求、阶段决策 | 0.5 | review.md、open issues、后续 PoC proposal |

[D] 不运行编译、板测或高负载分析。不能访问内部配置时将相应行标记 UNKNOWN，并列出请求对象。第一阶段验收不是性能收益，而是准确明确技术边界和下一步可验证假设。

## 11. 给 WebEngine / HQ 团队的问题与数据请求

1. 原始韩文报告与 ABBA 逐次数据：A/B2 是否只有 layout 差异？是否保持完全相同 PGO/LTO/ICF/MLGO？报告中 MB、.text RSS、major fault 的采集口径和样本量是什么？
此项证据留在受控档案。
3. 每个 DSO 的原始 entry trace、Phase 0/1 定义、训练场景权重、Orderfile、生成脚本版本、是否有 patch/remapping、原始和有效符号计数。
4. 匹配的 instrumented/release unstripped ELF、link map、Build ID、LTO/ICF/GC 日志（已有则提供，不要求本轮重建）；是否能提供实际排序区间及 thunk 统计？
5. AutoFDO 原始 perf.data 是否保留 timestamp、MMAP、Build ID、call chain、event metadata、lost samples？ARM32 和 AArch64 设备分别支持什么事件？是否允许离线复用？
6. 当前 PGO/AutoFDO/BOLT 的真实流水线、profile 刷新触发条件、BOLT 是否部署于 AArch64 或存在内部 ARM32 port？最终布局由谁拥有？
7. 核对 regeneration 的人力、构建耗时和端到端成本，并预先定义验收条件。
8. 预期由 WebEngine 还是 Toolchain 负责 profile 生命周期？GCC 需求具体对应 GCC+BFD、GCC+LLD 或其他组合？

## 12. Linux Kernel（独立低优先级课题）

[A] 正常运行的 kernel core text 常驻，不期待用户态 SO 文件 demand paging 类型的 major-fault 收益。潜在价值在 I-cache、I-TLB 与调用局部性；还需考虑 `.init.text` 释放、`noinstr`、异常/中断入口、linker script、module layout、ARM unwind、架构特定边界及安全约束。与已开展的 Kernel LLD 适配保持独立；先做源码调查和目标场景定义，不在首期实施。

## 13. 最终决策建议

[D] 当前只批准 Phase 1。研发优先顺序：真实匹配与布局审计 → 原生 Temporal PGO/BP 对照 → AutoFDO 原始采样复用 → ARM32 page/thunk-aware 算法。对于具体 LLVM patch，采用 evidence-first：先量化原生算法缺点，再提出改进；若无法证明新算法收益，则复用原生实现并保留诊断与自动刷新能力即可。

期望最终形成三项可独立交付的成果：

- **LLVM Native Code Layout Evaluation**：上游能力、适配边界、可重复基线及推荐配置。
- **Unified Profile / Orderfile Skill**：采集复用、生成、验证、版本管理、刷新及回退。
- **ARM32 Memory-oriented Layout Enhancement**：若通过 G5，交付具有可复现启动/内存收益的 LLVM LLD 算法增强；否则交付负面结果和原因，不强行修改 LLVM。

## 附录 A. 公开证据与后续源码核查入口

本次核查日期：2026-12-02。行号为对应 GitHub 文件的常规一基行号；内部 patch 可能改变行号。下列 V 编号是已核对的公开资料，不代表本地源码已核对。

- **V1** Chromium 官方 Orderfile 说明（固定版本），原理、入口插桩、聚类与 CI：[历史版本](https://chromium.googlesource.com/chromium/src/+/b75daeaaebc81692e63a059a644c8e07ad1508e4/docs/orderfile.md)，[PGO 关联说明](https://chromium.googlesource.com/chromium/src/+/f342b7fadc7085a89c032904e38566e4c7c9d5d5/docs/orderfile.md)。不同版本对 ARM32/ARM64 的 PGO 关联策略可能有差异，需按目标分支核查。
- **V2** [Clang Users Manual — Temporal Profiling](https://clang.llvm.org/docs/UsersManual.html#ftemporal-profile)：IRPGO timestamp、profdata order、LLD direct profile。
- **V3** [LLVM 22.1.8 Writer.cpp, buildSectionOrder](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Writer.cpp#L1016-L1079)；[sortISDBySectionOrder](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Writer.cpp#L1080-L1151)；[sortSection](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Writer.cpp#L1153-L1169)。重点依据：精确符号查找、优先级叠加、局部排序、中间插入。
- **V4** [LLVM commit 0154dce8d39d2688b09f4e073fe601099a399365](https://github.com/llvm/llvm-project/commit/0154dce8d39d2688b09f4e073fe601099a399365)，[官方提交邮件](https://lists.llvm.org/pipermail/all-commits/Week-of-Mon-20250127/201582.html)，2025-02-02，ELF BP options。
- **V5** [LLVM 22.1.8 BPSectionOrderer.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/BPSectionOrderer.cpp#L57-L91)：候选 section 过滤及 root symbol mapping。
- **V6** [LLVM BOLT README](https://github.com/llvm/llvm-project/blob/main/bolt/README.md)：支持的 ELF 架构、符号与 relocation 输入条件、sampling-based post-link optimization。

以下是 Phase 1 进一步核查入口（不是本次已完成的源码审计）：

- [LLD Options.td](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Options.td)、[Driver.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Driver.cpp)、[CallGraphSort.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/CallGraphSort.cpp)。
- [LLD ARM.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Arch/ARM.cpp)、[Thunks.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Thunks.cpp)、[LLVM LTO](https://github.com/llvm/llvm-project/tree/llvmorg-22.1.8/llvm/lib/LTO)。
- [LLVM llvm-profdata](https://github.com/llvm/llvm-project/tree/llvmorg-22.1.8/llvm/tools/llvm-profdata)、[llvm-profgen](https://github.com/llvm/llvm-project/tree/llvmorg-22.1.8/llvm/tools/llvm-profgen)、[LLD ELF tests](https://github.com/llvm/llvm-project/tree/llvmorg-22.1.8/lld/test/ELF)。
- [Chromium cygprofile](https://chromium.googlesource.com/chromium/src/+/main/tools/cygprofile/)、[Chromium compiler GN](https://chromium.googlesource.com/chromium/src/+/main/build/config/compiler/BUILD.gn)。

## 附录 B. 状态标记

| 项目 | 当前状态 |
|---|---|
| HQ 数据 | REPORTED / RAW_DATA_PENDING |
| LLVM 22.1.8 upstream BP 和 Writer 行为 | SOURCE_VERIFIED |
| Tizen 默认 flags 与本地 patch | UNKNOWN |
| WebEngine 实际匹配率和布局符合度 | NOT_MEASURED |
| AutoFDO sampling orderfile | PROPOSED |
| Page-aware / Thunk-aware LLVM enhancement | RESEARCH_HYPOTHESIS |
| 编译、板测、产品验收 | NOT_EXECUTED |
| GitHub 提交与分支修改 | NOT_PERFORMED |
