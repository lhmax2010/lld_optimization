# Tizen LLVM Profile-Guided Code Layout Optimization

> 公开归档版。证据范围见[归档说明](PUBLIC_ARCHIVE.md)。
## 面向低内存 TV 的 Orderfile、AutoFDO 与 LLD 布局优化技术设计

**版本：** v1.2 / Design Freeze Candidate　 **日期：** 2026-12-02（修订日；本地评审基准日 2026-12-01）
此项证据留在受控档案。
**当前授权建议：** 仅 Phase 0 证据冻结及经门禁批准的 Phase 1 静态调研；后续编译、板测及源码修改须独立批准。[当前项目状态](#项目状态更新)

## 0. 执行摘要

本项目不重复 WebEngine 团队的 Chromium Orderfile 移植，而是建立面向 Tizen 的通用 Profile-Guided Code Layout Optimization 能力。优先解决三个问题：现有 LLD 布局是否真实生效；LLVM 原生算法能否降低维护成本；能否利用现有 AutoFDO 采集数据生成适合低内存设备的启动布局。只有证实上游算法存在可量化不足，才开展 LLVM 源码级增强。

**三项核心建议**

1. P0：以 LLVM 22.1.8 为基线，建立可解释的 Orderfile 验证工具，确认 ThinLTO、ICF、Outliner 和 ARM Thunk 对实际布局的影响。
2. P0：对比 Chromium Orderfile、LLVM Temporal PGO、LLD Balanced Partitioning 和 Call Graph Sort；同时验证 AutoFDO 原始采样数据复用的可行性。
3. P1：以 ARM32 为重点，研究 page-aware、branch-range-aware 的混合排序；优先外部算法 PoC，证明价值后再考虑 LLD patch 和上游贡献。

**关键源码发现 [C1,C12；LOCAL_SOURCE_VERIFIED（本地核查报告，归档待完成）]：** LLVM 22.1.8 已具备 ELF Balanced Partitioning 实现。显式 Orderfile 优先于基础布局算法，未列出的 section 可继续使用基础排序。对于分支距离受限且足够大的可执行 section，LLD 可能将有序区插入未排序区中间以减少 range-extension thunk。因此，验收不能把“所有启动函数位于 .text 最前面”当作必要条件。

### v1.2 决策摘要

[D] 本版优先核查默认 CDSort、Temporal Trace 完整性、E/F 名称映射差异。优先验证现有 Orderfile + CDSort 是否足够，再研究 BP + CDSort 的混合布局。Sampling-only 不作为必须替代插桩的目标。当前状态 **READY_FOR_STATIC_INVESTIGATION**：设计范围冻结候选，批准 Phase 1.1 只读调查并补齐 Phase 0 证据；G0 实验准入仍未通过，不批准编译、采集、板测或源码修改。

### 证据约定

- **[Vn]**：前轮公开源码或官方文档证据，见附录 A；上游文件身份及行锚尚待复核。**[Cn]**：工具链 本地源码核查报告（2026-12-01，身份见附录 A）。C1–C5、C8、C10、C12、C13 的本地验证状态按该报告记录；逐文件原始哈希归档仍待完成，不代表本文编写者独立复核。
此项证据留在受控档案。
- **[A]**：假设、待验证判断、估算或待确认的本地配置。
- **[D]**：设计决策、候选接口、拟定实验与验收规则，不是已实现功能或已有测量。

本文未访问下游团队原始韩文文件、本地 LLVM 源码、内部源码或设备，也未执行编译、板测、GitHub 写入。所有后续实验均为设计。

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

[D,C6] 扩展为三粒度离线敏感性分析：实际 VM page（报告称 4 KiB，待设备确认）、64 KiB fault-around 窗口代理、实际 rootfs 压缩块大小（未知时只报告参数化结果）。对每个粒度按文件偏移区间取并集，保留每个 DSO 的文件身份；报告 phase 0/1、累计及每场景分布。64 KiB 只是模型参数，不等同实际读取粒度；fault-around 可映射已在 page cache 的页，readahead、回收、压缩块及存储请求合并均影响实际 I/O。文件偏移块代理也不等同 squashfs 物理块映射。独立报告驻留 RSS/PSS、major/minor faults、存储读取字节/请求及解压成本（可观测时）；不从静态模型直接推导实测收益。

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

[A] Tizen 默认是否启用该参数未知。Phase 1 收集 RPM spec、宏、GN args、实际 response file、LTO 后端配置；以代表性目标文件和 link map 判断实际粒度，而不是仅检查宏。记录平台 Clang/LLD 版本、目标 triple、-mthumb、PIE/PIC、strip、LTO、GC、ICF、outliner、linker script。新增 [C9]：检查 `.text.hot.*` / `.text.unlikely.*`、`-z keep-text-section-prefix`、`-fsplit-machine-functions` 及 `.cold` 片段（尤其 AArch64），记录实际 output section / ISD 边界和函数片段映射。

### 3.2 ThinLTO 与符号匹配

[V3] LLVM 22.1.8 `buildSectionOrder` 通过 `sym.getName()` 精确查找列表，并遍历全局与本地符号；同一 section 取最优排序优先级。未找到符号可产生 warning；找到符号不等于拥有可排序的 live code section。

[A] ThinLTO promotion/renaming、internalization、inlining、clone、dead stripping 可能使训练符号与最终对象不一致。Internalization 本身不必然失配，因为 LLD 也遍历本地符号。`.llvm.<hash>` 不应无条件剥除：不同 TU 的静态同名函数可能冲突。

[D] 关联链：训练 ELF offset → 符号及 TU 身份 → LTO 后对象 → live input section → ICF 代表 section → 最终 ELF range。优先 exact match；只有唯一且有来源证据时允许归一化映射。重复本地符号、无法辨别别名、缺少中间证据一律标记 ambiguous/unknown，不伪造匹配。

[C4,V5] `llvm-profdata order` 输出 IR 名称，文件身份以注释表示；LLD `getLines` 忽略注释。E 组精确匹配可能漏掉 promotion 后的名字，亦可能同时命中多个 TU 的同名 static。F 组 BP 的 `getRootSymbol` 对 `.llvm.`、`.__uniq.`、`.Tgm` 等后缀归一化，可能增加命中也可能制造歧义；代表符号选取和 ICF 过滤亦影响覆盖。E/F 均须输出一对多及多对一映射、有效 section 集合和歧义报告；不得把命中数当准确率。E2 仅允许有证据的唯一身份修正，不盲目剥除后缀。

### 3.3 排序优先级与 ARM 特殊行为

[V3] LLVM 22.1.8 Writer.cpp `buildSectionOrder`：启用 BP 时先计算 BP；否则有 call graph 时计算 call-graph order；再叠加显式 orderfile 优先级。`sortISDBySectionOrder` 在受限分支目标、大 section 条件下选取中间插入点。排序受 InputSectionDescription 与后续特殊排序规则限制，`.init`、`.fini` 不排序。不能假定 BP 与 call graph 同时启用会混合优化。

[C2] LLD 默认 `--call-graph-profile-sort=cdsort`，显式 `none` 禁用。CGProfilePass 默认在相关 pipeline 中，但有效边取决于 entry count、profile 和后端实际输出；不能推定每个 AutoFDO 产物都有有效边。A0/G 默认可能已有 CDSort，B1/E1 的未覆盖部分仍可用 CDSort；BP startup 分支替代 call graph sort，即使显式开启也不能视为混合算法。须记录实际选项、有效边数和排序分支。

[C8] ARM thunk spacing：支持 J1/J2 编码时 16 MiB − 0x30000；不支持时约 4 MiB（精确公式以本地源码复核）。中间插入判断针对 executable ISD，要求有 ordered sections、非零 spacing、ISD totalSize 达阈值；不是整个 `.text` 大小。大型 WebEngine ISD 可能触发，不能断言必然发生。

[D] 验证按可排序区间计算相对顺序，记录实际 ordered region 起止位置、未排序前缀/后缀和 thunk；不要求全 ELF 绝对地址单调覆盖所有列表项。

### 3.4 交互与回归风险

| 机制 | 判断 / 待验证行为 | 验证产物 |
|---|---|---|
| ICF | [C5] ICF 在排序前运行，符号 section 指向代表 section，显式排序命中折叠符号时优先级落于代表 section；BP 跳过 repl != sec 的候选。实际代表符号覆盖仍需验证；匹配与唯一布局单元分开统计 | ICF log、map、ELF aliases |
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

[D] 验证构建不使用 `--no-warn-symbol-ordering`；`--verbose` 不视为完整匹配报告。保留 stderr、link map 和 unstripped ELF；发布构建可另行控制警告，但门禁不能被抑制选项绕过。Temporal merge 必须显式审计单条 trace 长度与 reservoir 上限，见 §4.1；禁止未报告截断。测试应与同参数 baseline 比较。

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
# 示例候选值，不是产品默认；按原始 trace 分布和资源预算确定
export LC_ALL=C
find profiles -type f -name '*.profraw' -print | sort > profraw.list
# 清单路径不得含换行；另存每项 SHA256、工具 SHA256 与参数
llvm-profdata merge --input-files=profraw.list --num-threads=1 \
  --temporal-profile-max-trace-length=200000 \
  --temporal-profile-trace-reservoir-size=200 -o code.profdata
llvm-profdata show --temporal-profile-traces code.profdata
llvm-profdata order code.profdata -o code.orderfile
clang++ -O2 -fprofile-use=code.profdata -ffunction-sections -fuse-ld=lld \
  -Wl,--symbol-ordering-file=code.orderfile code.cc -o release
# 替代布局路径（不叠加显式 orderfile 做首轮对照）
clang++ -O2 -fprofile-use=code.profdata -ffunction-sections -fuse-ld=lld \
  -Wl,--irpgo-profile=code.profdata,--bp-startup-sort=function code.cc -o release_bp
```

[A] Tizen compiler-rt profile runtime 支持、DSO profile 刷出、多进程合并、ARM32 资源开销、版本兼容性均需验证。固定相同的 IRPGO profile 才能分离 layout 与编译优化收益。上述命令只是端到端能力示例；正式 E/F 对照固定 Release 编译 profile（允许其与布局 profile 独立），禁止以不同编译优化输入比较布局。

#### Temporal Profile Integrity Gate [C3,D]

此项证据留在受控档案。

[C14] raw trace 按首次访问时间戳升序排列（InstrProfReader.cpp:491），截断保留前 N 项（InstrProfWriter.cpp:338–339）。因此 13.0% / 6.9% 只是单条 trace 的数量比例，不代表启动阶段信息损失。若业务 Phase 0 边界落在截断点之前，所保留 trace 的 Phase 0 前缀不受长度截断影响；reservoir 丢弃整条 trace 是独立风险。记录每条 trace 的原始长度、保留长度、Phase 0 边界位置、各阶段保留函数/字节数及跨 trace 覆盖率。业务 marker 与 temporal timestamp 的可靠关联尚待调查；无法关联则标 UNKNOWN，不宣称 Phase 0 完整。

[C15,D] InstrProfWriter.h:55 的默认构造 std::mt19937 使用固定默认种子；抽样仍受输入顺序、合并路径与执行环境影响。固定排序 manifest、各输入 SHA256、LC_ALL=C、单线程参考 merge、工具版本/二进制 hash、构建环境、显式上限及完整 merge DAG。路径及输入顺序纳入记录。分别检查 binary reproducibility（profdata SHA256）和 semantic reproducibility（保留 trace、函数集合及布局）；不承诺尚未测试的确定性。不同 reservoir 参数的多级 merge 可能引入偏差，优先从原始输入重建。

### 4.2 Balanced Partitioning 源码调研

[V4] 2025-02-02 上游提交 0154dce8… 增加 ELF BP 参数。该提交属于 LLVM 21 开发时期；LLVM 22.1.8 标签已有相关实现 [V3,V5]，实际 Tizen RPM 待核对。[C12] 本地核查确认 21.1.1 已包含 BPSectionOrderer.cpp，tarball 哈希已报告，官方身份待核验。`BPSectionOrderer.cpp` 过滤空、dead、ICF folded 等 section，并使用 root symbol 映射；它与显式 Orderfile 的精确匹配路径不同。

[D] 重点阅读 `lld/Common/BPSectionOrdererBase.inc`、`llvm/Support/BalancedPartitioning.h` 等候选路径（以实际 tag 文件清单确认）。分析 trace 权重、section size、root symbol 碰撞、分区目标、稳定性、时间复杂度；区分 startup sort 与 compression sort，后者不能直接等同 RSS 优化。`--verbose-bp-section-orderer` 用于诊断但仍需要独立验证最终页布局。

### 4.3 Call Graph Sort / AutoFDO

[A] `.llvm.call-graph-profile` 是否产生有效数据，取决于 PGO/SamplePGO 版本、后端及 LTO 配置。需检查 section、relocations 和边权，而非只检查 `--call-graph-profile-sort`。普通 call graph 侧重调用权重，不一定能恢复时间阶段信息。

[D] 默认 CDSort [C2]，用 `-Wl,--call-graph-profile-sort=none` 和 `-Wl,--call-graph-profile-sort=cdsort` 显式对照；检查实际平台是否保留此接口。A0 与显式 CDSort 等价时只保留一个物理构建，但保留逻辑记录。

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

### 5.2.1 采样可行性与留出集

此项证据留在受控档案。

[C13] `llvm-profdata order --num-test-traces` 提供粗粒度留出评估（约每页 32 函数，未匹配函数跳过）；记录训练/测试划分、未匹配数及覆盖率，不能用它代替真实 section size、页集合或实机 fault。使用独立业务留出集防止调参泄漏。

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

`startup_pages` 按 §2.1 多粒度模型、场景、时间阶段和文件身份统计页并集，可加权 phase 0；`hot_edge_cost` 可用调用边权重乘归一化地址距离或跨页指示；thunk 项基于真实 relocation 类型、预计距离和目标约束，仅作为预测；padding 按 section alignment 估计。各项归一化到固定 baseline，零基线需采用明确定义的尺度；权重通过训练集确定，留出集只验证不调参。

[D] 先评估原生 BP 是否已解决主要页成本。外部原型：以 section size、alignment、relocations、phase trace 构造模拟布局；比较 first-seen、Chromium、BP、greedy packing、局部交换。避免盲目按页强制对齐，因为会增加 padding；对大型跨页函数不假设仅入口页被访问。仅当离线模型改善且最终 relink、实机均复现，才提议 LLD 集成。

### 6.2 Thumb-2 branch-range-aware 布局

[V3] 上游已经在适当条件下采用中间插入策略，以降低进入/离开 ordered region 的 thunk 压力。不能将该策略作为新的发明。

[D] 候选研究：针对 relocation 边构建 branch-distance cost；识别跨热冷区高频调用边、不同 branch 类型、PLT/veneer/interworking 约束。比较默认中间插入、前置（仅受控实验）、分区布局及考虑边权的局部调整。最终以实际链接后 thunk count/bytes、padding、.text size、运行时性能为准，模型不代替 LLD relocation/relaxation。

### 6.3 LTO-aware matching / diagnostics

[D] 优先独立 validator，不修改 LLD。若最终 ELF、map、LTO artifact 无法解释关键失配，则考虑增加结构化诊断（候选 `--symbol-ordering-report=<path>`，非现有选项）。报告应描述 exact/present/orderable/selected、冲突、合并、最终排序区间，区分语义匹配与布局优先级；不默认修改匹配语义。候选 patch 必须提供 lit 测试、性能开销评估和可关闭接口。

### 6.4 Hybrid 布局与最终所有权

[C16,D] E1 已实现离线 BP（llvm-profdata.cpp:3433–3437）+ residual CDSort，不能将简单拼接视为创新。先比较 E1/F0，并用 E0/E2 控制匹配差异。仅当 F0 启动明显优于 E1、E1 稳态明显优于 F0（按预先批准的指标和重复性判断），或出现其他有证据的互补需求，才启动 replay。

- J0：从 F0 还原实际 BP 成员及排序，使用显式 orderfile、CDSort none、BP OFF，验证可重放性。
- J1：固定 J0 的 orderfile，开启 CDSort，评估剩余 section 的收益及启动回退。
- J2：只有 replay 证明价值且受现有接口限制时，才提交原生 link-time BP + residual CDSort patch 提案，须过 G5。

[D] BP Layout Replay Tool 输入为 F0 link map、unstripped ELF、原始 temporal profile、可用 BP 诊断和 ICF/ISD 证据。仅提取确证的 BP 成员，保留 input section、对象身份、代表符号、ICF representative、ISD、rank、size、final address；排除无证据成员及 thunk/padding。禁止把全部 llvm-nm -n 输出当作 orderfile，否则可能耗尽 residual 集合。CallGraphSort.cpp:247 的 --print-symbol-order 仅输出 call graph sort，不能直接导出 BP。map/nm 未必足以识别 BP 成员；不能可靠还原则标 BLOCKED，提出最小诊断接口（候选 --bp-dump-section-order=<path>，非现有选项），单独批准后才实现。J0 验收比较成员集合、ISD 内相对排序、歧义、页分布、thunk 和 padding；不要求绝对地址相同。J1 比较 J0 与 E1/F0；保留相同编译输入和有效 residual 边。优先级：P0 原生能力、身份映射及 Profile 完整性；P1 replay、AutoFDO 复用；条件性 P1 page/thunk-aware，条件性 P2 J2。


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

[D,C10] N = 去重后的输入符号条目数；原始行数、注释/空行数、重复次数单独报告。LLD 对重复符号有诊断。M = 可证实存在的精确匹配条目；O = 可证实映射至 live executable 排序单元的条目；U = 无法解释的条目。raw exact=M/N、effective=O/N、unresolved=U/N。N=0 阻断；eligible rate 另列经证据确认的排除项，不替换原始分母。

[D] 每条记录：input_symbol、source_identity、phase、weight、status、matched_symbol、section_id、ICF representative、final range、evidence path。状态：EXACT_UNIQUE、NORMALIZED_UNIQUE（须有身份依据）、AMBIGUOUS、ICF_ALIAS、INLINED、ELIMINATED、PRESENT_NOT_ORDERABLE、UNMATCHED、UNKNOWN。匹配方式和存活/可排序状态分别编码，避免互斥分类丢信息。没有证据不豁免 missing；一对多命中不计为唯一身份正确。

[D] 同时报 N-based rate、唯一可排序 section 覆盖率、phase 0 字节加权覆盖率：以冻结的参考训练代码范围并集为分母，已可信映射且可排序的参考范围并集为分子；共享 ICF 字节只计一次，未知大小单列并报告缺失比例，不能以零代替。另报最终 live section 字节覆盖（不同分母，不混算）。跨构建大小变化不以 release 字节替换参考权重。缺少可靠参考范围则字节指标 UNKNOWN，不自动通过。

[D] Order compliance：同 ISD 内唯一 section 成对逆序率 O(n log n)，相同地址 alias 不算逆序；跨区间不可比较项、实际 ordered span 单列。BP 不以外部名单顺序作为正确性必要条件，检查其实际输出排序/section 优先级和有效覆盖。按 §2.1 输出页成本、热代码 density、thunk、padding、.text、RELR。

### 7.3 初始门禁与刷新

[D] 建议初始阈值（不是行业标准）：effective rate ≥95% 进入下一验证；90%≤rate<95% 告警并人工评审；80%≤rate<90% 重新训练建议且不得自动发布；<80% 阻断复用。先用真实基线校准，避免合理的 inlining/GC 触发误判。关键 phase 0 函数缺失、Build ID 错配、ABI/功能回归、不可解释的布局失败直接阻断，不因高匹配率豁免。性能验收独立于静态匹配率。phase 0 字节加权覆盖同时采用候选 95%/90%/80% 门限，任一维度更差则采用更严格状态；基线校准后再批准实际政策。未知字节覆盖、歧义关键项及截断不得自动晋升。

[D] 触发重新生成：major version、架构、业务阶段定义变化；LLVM/LTO/MLGO/PGO 策略变化触发兼容性检查；普通 commit 更新检查 symbol drift；阈值下降、留出场景回退、profile 超期触发 refresh。Google 的 CI 有 PGO 与 orderfile 关联的先例 [V1]；Tizen 不应直接照搬 Android bot。

[D] Profile manifest 记录 source commit、binary SHA256/Build ID、compiler/linker build、flags hash、architecture、DSO identity、scenario version、profile SHA256、algorithm version、timestamp、validation result。刷新流程：冻结基线→计划→批准采集→生成候选→静态门禁→实机验收→批准晋升→保留上一版本以便 rollback。任何失败维持已批准基线或显式禁用布局，不自动发布未知候选。

## 8. 验证方案与实验矩阵（后续批准后执行）

### 8.1 分层实验设计

[D] L0 为人工可检查小型 ELF：普通函数、静态同名函数、weak/COMDAT、LTO promotion、GC、ICF alias、outliner、ARM/Thumb 混合调用、长距离分支、unwind、linker script、RELR。每个 case 至少包含正向和负向输入；不需要 WebEngine 全量编译即可发现匹配和排序问题。

此项证据留在受控档案。

L2 为固定编译配置的布局对比；L3 为整机功能、启动、内存和稳态验证。所有产物先冻结版本和构建命令；跨架构结果分开评估。

| Group | Release 编译输入 | 布局来源 | CDSort | BP | 目的 |
|---|---|---|---|---|---|
| A0 | 固定 R | 产品实际默认 | 默认 | 产品实际 | 真实基线，核查是否含其他布局 |
| A1 | R | 无 | none | OFF | 无 profile layout 基线 |
| A2 | R | 无 | cdsort | OFF | CDSort 独立收益 |
| B0 | R | Chromium orderfile | none | OFF | 插桩布局独立收益 |
| B1 | R | 同 B0 | cdsort | OFF | residual CDSort |
| C0 | R | sampling orderfile | none | OFF | 采样布局 |
| C1 | R | 同 C0 | cdsort | OFF | residual CDSort |
| E0 | R | temporal profdata order 原始 | none | OFF | 离线 BP 文本布局 |
| E1 | R | 同 E0 | cdsort | OFF | 离线布局 + CDSort |
| E2 | R | E0 唯一身份修正 | none | OFF | 匹配修正影响 |
| F0 | R | 同 temporal profile 直接读入 | none | ON | link-time BP |
| J0 | R | F0 BP 成员重放 orderfile | none | OFF | 验证重放正确性 |
| J1 | R | 同 J0 | cdsort | OFF | residual CDSort 收益 |
| J2 | R | native BP + residual CDSort 候选 patch | 受控 | ON | 条件性 G5，非现有功能 |
| K0–K3 | AArch64 固定 R64 | LLD-only / BOLT-only / LLD+BOLT 不重排 / LLD+BOLT 重排 | 固定并记录 | OFF | 最终布局控制 |

[D] R 为同一 target、源码、编译 flags、PGO/AutoFDO 编译 profile、LTO 与优化输入；布局 profile 可独立。若必须改变编译 profile，建立独立 R' block，重复 A1/A2 等基线，不跨 block 归因。A1/A2 隔离 CDSort；B0/B1、C0/C1、E0/E1 隔离叠加；B0/C0 仅在固定生成算法、场景及映射后解释采样来源差异；E0/E2 隔离名称修正。E2/F0 是 Offline Function Ordering vs Link-time Section Ordering：两者都使用 BP 家族，仍存在 IR/section size、代表符号、ICF、映射差异。须输出匹配报告并尽量统一有效集合、trace、权重和约束；不能完全控制时仅报告端到端差异，不声称纯算法因果。E1/F0 还混有 CDSort residual 差异，禁止当纯排序比较。A0 等价 A2 时去重构建；无有效 call graph 时标记 NOT_APPLICABLE。K 组 BOLT-only 的前置 LLD 不启用 profile layout，组合组固定相同前置布局与 BOLT profile；最终 ELF 再验收。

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
| G5 LLVM patch | E1/F0 与 J0/J1 证明互补收益且现有接口存在实质限制；测试、源码 review、兼容性与维护评估通过；诊断 patch 单独审批 |

此项证据留在受控档案。

## 9. 风险、约束与回退

| 风险 | 影响 | 缓解 / 退出条件 |
|---|---|---|
| Temporal trace 默认截断 / reservoir 丢失 | E/F 输入不完整 | §4.1 phase-aware 门禁，原始数据重建 |
| Merge 顺序及环境变化 | profile/replay 不可复现 | 固定 manifest、hash、并行度、DAG，双重可复现检查 |
| BP 成员无法识别 | replay 错误或 residual 被耗尽 | J0 门禁；必要时单独申请诊断接口 |
| CDSort 默认开启 / BP 排斥 CDSort | 布局收益误归因 | §8.1 显式参数与有效边检查 |
| BP root symbol 碰撞 | 高匹配数但身份错误 | 歧义报告、唯一身份证据、E2/F0 对照 |
| 页模型与真实 I/O 不一致 | 高估收益 | 多粒度敏感性和独立实测 |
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
| 0 | 设计与证据冻结 | 1–2 人日（估计） | provenance、closure、矩阵、完整性协议；批准后进入 Phase 1 |
| 1 | 静态源码、版本、配置、数据需求调查 | 3–5 人日 | 源码行级 evidence matrix、设计评审、G0 |
| 2 | 小型 ELF / lit 正确性验证，validator v0 | 3–5 人日 | L0 fixtures、测试报告、G1 |
| 3 | 现有 WebEngine 产物静态分析、原生算法基线 | 5–10 人日 | 匹配/页/布局报告、G2；实机另授权 |
| 4 | AutoFDO sampling orderfile PoC | 10–15 人日 | profile adapter、算法基线、覆盖率分析 |
| 5 | Page-aware / ARM thunk-aware 原型及必要 LLVM patch | 15–30 人日 | 算法评估、可选 patch、G3/G5 |
| 6 | CI refresh、产品化与其他 ELF 扩展 | 10–15 人日 | Skill、policy、验收与回退说明、G4 |

[D] Phase 0 剩余证据归档与 Phase 1.1 可并行进行只读 paper review；后续实验须通过 G0-design 和 G0；Phase 2/3 有独立输入要求，Phase 4 依赖原始采样能力，Phase 5 必须经过 go/no-go 决策。按单人串行粗略合计 47–82 人日（含 Phase 0），未计设备排队及完整产品验证时间；部分工作可并行。不得将该估算视为已批准项目计划。

### 10.0 Phase 0：设计与证据冻结（剩余归档并入 Phase 1.1）

[D] 只读记录本地源码路径、git commit/status/tag（若有）、tarball 来源、SHA256、patch 清单；逐文件与固定上游 tag 比较。关键文件 Writer.cpp、Driver.cpp、BPSectionOrderer.cpp、ICF.cpp、ARM.cpp、Args.cpp、Utils.cpp、PassBuilderPipelines.cpp、llvm-profdata.cpp、InstrProfWriter.cpp/.h、InstrProfReader.cpp、CGProfile.cpp、CallGraphSort.cpp、BPSectionOrdererBase.inc、Symbols.cpp。保留函数名、行范围、hash、证据文件；无 git 则记录 archive hash 和 patch 来源。不运行编译或板测。G0-design 要求来源明确或缺口获审阅、所有 P0 文档问题关闭、实验矩阵与 trace/匹配/页模型协议冻结。平台 RPM 身份可作为 Phase 1 调研缺口，但不得提前宣称已验证。当前 READY_FOR_STATIC_INVESTIGATION；逐文件证据归档、官方来源及平台身份待完成，实验 G0 未通过。

### 10.1 Phase 1 工作包（正式静态调研）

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
8. TV rootfs 文件系统类型、压缩块大小、实际 VM page、fault-around/readahead 配置及可获取 I/O 指标是什么？
9. 是否可提供原始 temporal trace 长度、reservoir 策略、CGProfile 有效边及本地 LLVM patch 清单？
10. 预期由 WebEngine 还是 Toolchain 负责 profile 生命周期？GCC 需求具体对应 GCC+BFD、GCC+LLD 或其他组合？

## 12. Linux Kernel（独立低优先级课题）

[A] 正常运行的 kernel core text 常驻，不期待用户态 SO 文件 demand paging 类型的 major-fault 收益。潜在价值在 I-cache、I-TLB 与调用局部性；还需考虑 `.init.text` 释放、`noinstr`、异常/中断入口、linker script、module layout、ARM unwind、架构特定边界及安全约束。与已开展的 Kernel LLD 适配保持独立；先做源码调查和目标场景定义，不在首期实施。

## 13. 最终决策建议

[D] 当前批准范围建议为 Phase 1 静态调研，第一步 WP1.1 源码身份和实际配置冻结；Phase 0 剩余归档并入该工作包。研发优先顺序：真实匹配与布局审计 → 原生 Temporal PGO/BP 对照 → AutoFDO 原始采样复用 → ARM32 page/thunk-aware 算法。对于具体 LLVM patch，采用 evidence-first：先量化原生算法缺点，再提出改进；若无法证明新算法收益，则复用原生实现并保留诊断与自动刷新能力即可。

期望最终形成三项可独立交付的成果：

- **LLVM Native Code Layout Evaluation**：上游能力、适配边界、可重复基线及推荐配置。
- **Unified Profile / Orderfile Skill**：采集复用、生成、验证、版本管理、刷新及回退。
- **ARM32 Memory-oriented Layout Enhancement**：若通过 G5，交付具有可复现启动/内存收益的 LLVM LLD 算法增强；否则交付负面结果和原因，不强行修改 LLVM。

## 附录 A. Source Evidence Matrix（本地核查已报告，归档及官方认证待完成）

评审基准日：2026-12-01（本地核查报告）；设计修订日期：2026-12-02。下列身份和行号来自工具链 本地核查报告，本文编写者未独立访问这些文件。上游 tag 行锚暂不恢复。

| 对象 | SHA256（本地报告值） |
|---|---|
| llvm-project-22.1.8.src.tar.xz | `922f1817a0df7b1489272d18134ee0087a8b068828f87ac63b9861b1a9965888` |
| llvm-project-21.1.1.src.tar.xz | `8863980e14484a72a9b7d2c80500e1749054d74f08f8c5102fd540a3c5ac9f8a` |

本地报告：22.1.8 tarball 重新提取的 15 个文件与 src 目录一致：Writer、Driver、BPSectionOrderer、BPSectionOrdererBase.inc、ICF、ARM、CallGraphSort、Symbols、Args、Utils、PassBuilderPipelines、CGProfile、llvm-profdata、InstrProfWriter、InstrProfReader。逐文件 hash 清单尚未随文取得，临时来源为 `/tmp/claude-1000/-home-linhao-lss-LLD-Optimization/848d3a42-53ae-4c94-b369-2e55319b4bf0/scratchpad/local.sha`；WP1.1 应复制或重建至 workspace `Orderfile/evidence/source-provenance/`，同时补核 InstrProfWriter.h。保存 tarball.sha256、local.sha256、extracted.sha256、comparison.log、upstream-verification.log。官方 release 签名/attestation 或可信 checksum 待核对；无需重新下载完整 tarball。官方认证不自动证明 tag 文件行号或 Tizen RPM 身份，分别核验。

新增证据：C14 InstrProfReader.cpp:491、InstrProfWriter.cpp:338–339；C15 InstrProfWriter.h:55（待补文件哈希）；C16 llvm-profdata.cpp:3433–3437、CallGraphSort.cpp:247。C14/C16 为本地核查报告覆盖文件中的新增定位，C15 为本地报告但文件身份待补核。

| ID | 文件 / 证据 | 本地报告定位 | 状态 |
|---|---|---|---|
| V1 | [Chromium orderfile.md](https://chromium.googlesource.com/chromium/src/+/b75daeaaebc81692e63a059a644c8e07ad1508e4/docs/orderfile.md) | 不适用 | 前轮公开文档证据 |
| V2 | [Clang Temporal Profiling](https://clang.llvm.org/docs/UsersManual.html#ftemporal-profile) | 不适用 | 前轮公开文档证据 |
| V3/C1 | [Writer.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Writer.cpp) | buildSectionOrder 1104–1169；sortISDBySectionOrder 1172–1245；sortSection 1247 起 | LOCAL_SOURCE_VERIFIED（本地报告）；上游锚待复核 |
| V4/C12 | [ELF BP commit](https://github.com/llvm/llvm-project/commit/0154dce8d39d2688b09f4e073fe601099a399365) | 本地 21.1.1 BPSectionOrderer.cpp 存在 | 前轮公开证据 / LOCAL_SOURCE_VERIFIED（本地报告） |
| V5/C1/C4 | [BPSectionOrderer.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/BPSectionOrderer.cpp) | runBalancedPartitioning 65–101 | LOCAL_SOURCE_VERIFIED（本地报告） |
| V6 | [BOLT README](https://github.com/llvm/llvm-project/blob/main/bolt/README.md) | 不适用；需冻结版本 | 前轮公开文档证据 |
| C2/C5/C10 | [Driver.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Driver.cpp) | 1190；3505；1294–1298 | LOCAL_SOURCE_VERIFIED（本地报告） |
| C2 | [PassBuilderPipelines.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/Passes/PassBuilderPipelines.cpp) | 333/1667 | LOCAL_SOURCE_VERIFIED（本地报告） |
| C3/C13 | [llvm-profdata.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/tools/llvm-profdata/llvm-profdata.cpp) | 268–277；3440–3458 | LOCAL_SOURCE_VERIFIED（本地报告） |
| C4 | [Args.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/Common/Args.cpp) / [Utils.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/Common/Utils.cpp) | 82 / 17–22 | LOCAL_SOURCE_VERIFIED（本地报告） |
| C5 | [ICF.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/ICF.cpp) | 560–561 | LOCAL_SOURCE_VERIFIED（本地报告） |
| C8 | [ARM.cpp](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Arch/ARM.cpp) | 431–461 | LOCAL_SOURCE_VERIFIED（本地报告） |
| C6/C7/C9 | 本地技术评审；页模型、采样估算、section 配置 | §2.1/5.2.1/3.1 | REVIEW_REPORTED / DESIGN |

## 附录 B. 状态及证据等级

| 等级 | 定义 |
|---|---|
| UPSTREAM_VERIFIED | 固定 tag/commit、文件和行号可独立复核 |
| LOCAL_SOURCE_VERIFIED | 本地源码身份、文件 hash 与具体逻辑可复核 |
| PLATFORM_BUILD_VERIFIED | 实际 RPM 构建来源及产物证明 |
| RUNTIME_VERIFIED | 实际部署产物和运行测量证明 |
| LOCAL_SOURCE_VERIFIED（本地报告） | 本地核查团队已报告验证；本文未独立复核，原始逐文件清单待归档 |
| ASSUMPTION / DESIGN | 待验证假设 / 设计规则 |

| 项目 | 当前状态 |
|---|---|
| HQ 数据 | REPORTED / RAW_DATA_PENDING |
| LLVM BP、Writer、CDSort、trace、ICF | LOCAL_SOURCE_VERIFIED（本地报告） / UPSTREAM_RECHECK_PENDING |
| Tizen 默认 flags 与本地 patch | UNKNOWN |
| WebEngine 实际匹配及布局 | NOT_MEASURED |
| AutoFDO / hybrid / thunk-aware | PROPOSED / RESEARCH_HYPOTHESIS |
| 编译、板测、GitHub 写入 | NOT_EXECUTED |
| Phase 0 / Phase 1.1 | READY_FOR_STATIC_INVESTIGATION；原始证据归档待完成，实验 G0 未通过 |

## 附录 C. v1.0 → v1.1 Changelog / Review Finding Closure Matrix

文档整改 CLOSED 不等于源码/产品验证 CLOSED。所有需要原始源码的条目保持证据待核查。

| Finding | 文档处置 | 位置 | 证据状态 |
|---|---|---|---|
| 1 行号 | 本地定位独立记录，删除争议上游锚 | 附录 A/B、§10.0 | LOCAL_SOURCE_VERIFIED（本地报告）；归档待完成 |
| 2 CDSort 默认 | 显式 none/cdsort，控制残余排序 | §3.3/4.3/8.1 | LOCAL_SOURCE_VERIFIED（本地报告） |
| 3 trace 上限 | 单条长度与 reservoir 双门禁 | §3.5/4.1/9 | LOCAL_SOURCE_VERIFIED（本地报告） |
| 4 E/F 匹配 | 精确/归一化、歧义、E2 | §3.2/7.2/8.1 | LOCAL_SOURCE_VERIFIED（本地报告） |
| 5 ICF | 代表 section 与 BP 跳过折叠项 | §3.4/7.2 | LOCAL_SOURCE_VERIFIED（本地报告） |
| 6 页模型 | 三粒度及 RSS/fault/I/O 独立 | §2.1/11 | DESIGN / 平台参数未知 |
| 7 sampling | 数量级、三级目标、非强制替代 | §5.2.1 | 条件估算 |
| 8 ARM spacing | 量化并收窄到 ISD 条件 | §3.3/6.2 | LOCAL_SOURCE_VERIFIED（本地报告） |
| 9 section 粒度 | prefix、splitting、ISD | §3.1 | 实际 flags 待查 |
| 10 N 定义 | 去重、重复单列、字节权重 | §7.2/7.3 | DESIGN |
| 11 日期 | 统一评审基准日及日期语义 | 封面/附录 A | CLOSED |
| 12 LLVM 21 | 记录本地 21.1.1 证据转述 | §4.2/附录 A | LOCAL_SOURCE_VERIFIED（本地报告）；归档待完成 |
| 13 留出集 | 32 函数/页粗模型及覆盖率 | §5.2.1 | LOCAL_SOURCE_VERIFIED（本地报告） |
| 补充：最终布局 | 固定 R/R64，BP residual 研究、BOLT 所有权 | §6.4/8.1 | DESIGN |
| 补充：证据门禁 | Phase 0 与独立实验准入 | §10.0/附录 B | PENDING |

## 附录 D. v1.1 → v1.2 Finding Closure / Changelog

| Finding | 文档整改 | 剩余证据 |
|---|---|---|
| R2-1 provenance | 附录 A 记录两份 archive hash、15 文件一致性报告及关键文件补充 | 原始逐文件清单、官方认证、平台配置待查 |
| R2-2 trace 尾部 | §4.1 phase-aware prefix gate | 业务 marker 关联待查 |
| R2-3 reservoir | §4.1 固定 manifest、环境及双重可复现性 | InstrProfWriter.h hash 与实际复现待查 |
| R2-4 hybrid | §6.4/8.1 E1/F0 → J0/J1 → 条件性 J2 | BP 成员导出能力待查 |
| R2-5 等级及措辞 | 摘要、正文、附录统一本地报告等级和中性表述 | 官方与 RPM 证据独立待查 |

**第一步 WP1.1：** 在独立 workspace 只读取证，归档源码身份、源码/上游/平台差异、实际 Tizen 编译链接配置、WebEngine GN 和现有 AutoFDO/PGO/BOLT 配置（若可取得）。输出 `Orderfile/research/phase1/WP1.1_BASELINE.md` 与 evidence manifest；逐条标明路径、函数/行号、hash、证据等级、未知项和下一步。官方认证失败或缺少内部配置不得伪造证据，不阻断只读调查，但阻断相关实验归因。下一步 WP1.2 再深入符号匹配及排序调用链。

**最终状态：READY_FOR_STATIC_INVESTIGATION / NOT_READY_FOR_BUILD_OR_RUNTIME / NOT_READY_FOR_LLVM_PATCH。** 本版未执行源码签名认证、编译、板测、GitHub 写入或 LLVM 修改；保留 v1.0/v1.1。

## 项目状态更新

**2026-12-02。** WP1.1–WP1.4 已验收为 `PASS_WITH_OPEN_ISSUES`。WP1.5 已完成静态结项和 PoC 规划，Claude Review 为 `ACCEPT_WITH_CHANGES`。Phase 2.1a 获批并完成 Validator Core 离线验证。Validator 估算 3–5 人日、Phase 2 估算 7–12 人日，Sampling 独立排期。2.1b 待独立批准，实验 G0 尚未通过。上文状态字段记录 v1.2 设计冻结时点。[Phase 1 总报告](research/phase1/PHASE1_FINAL_REPORT.md) · [Phase 2 计划](research/phase1/PHASE2_EXECUTION_PLAN.md) · [v0a 验收](research/phase2/VALIDATOR_V0A_REPORT.md)

**Phase 2.1b 更新。** 用户已验收 2.1a，2.1b 获批并完成离线 Validator Extended。Validator v0 建议 `PASS_WITH_OPEN_ISSUES`。Phase 2.2a 和实验 G0 仍待独立审核。[Validator v0 整体验收](research/phase2/VALIDATOR_V0_REPORT.md)

**Phase 2.2a 更新。** 用户已验收并冻结 Validator v0。ARMv7l Native PoC 通过本地 G0、四组固定输入对照和尺寸门禁，验收建议 `PASS_WITH_OPEN_ISSUES`。Phase 2.2b 待独立授权，产品门禁另行处理。[2.2a 报告](research/phase2/PHASE2_2A_REPORT.md)

**Phase 2.2b 更新。** 用户已验收 2.2a，已完成同一合成 Temporal Profile 的 A1/A2/E0/E1/F0 原生链接与门禁验证。2.2b 建议 `PASS_WITH_OPEN_ISSUES`，真实 ARM32 Temporal runtime 在查验根缺 target profile archive。2.3 待独立授权。[2.2b 报告](research/phase2/PHASE2_2B_REPORT.md)
