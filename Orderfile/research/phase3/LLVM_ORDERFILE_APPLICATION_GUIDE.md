# LLVM Temporal Orderfile + AutoFDO/CDSort 应用指南

**适用基线。** 从同源 Temporal 插桩训练生成显式名单，将它用于固定 AutoFDO Release 链接输入，并按需打开平台 LLD 22.1.8 CDSort。FFmpeg ARMv7l 已有 L2 布局和 QEMU 功能证据。新目标的 linker 语义、匹配比例、预算和性能须单独验收。 [阶段总结](PHASE3_SUMMARY.md) · [源码语义](../phase1/WP1.2_CORRECTNESS.md)

## 1. 冻结产品基线

1. 对每个目标 DSO/可执行文件记录产品和源 revision、target triple、ABI、编译配置、SDK、sysroot 和实际 `ld.lld` 的 payload SHA256、`--version`、`--help`。把展开的链接 argv、输入对象及实际归档提取成员、ThinLTO backend 对象、版本/链接脚本、符号文件、Map、ELF、Build ID 和诊断锁进输入清单。
2. 记录 function sections 及实际 section 粒度，PGO/AutoFDO profile 身份、ThinLTO、ICF、GC、MachineOutliner、MFS、RELR、BP 和页面对齐配置。需要新增 function sections 时，先建两组共享的新基线，保留旧版作定性参照。以实际目标链接命令核对 GN / packaging 的配置。
3. 提前确定业务启动结束 marker、重复场景及独立 held-out、功能 oracle、尺寸/ARM thunk 门禁。对同一 profile、名单和链接保留生成版号与 SHA256。对每次编译/链接/镜像和设备实验独立记录批准范围。

[输入锁实例](evidence/g0/link-input-lock.json) · [平台配置矩阵](../phase1/TIZEN_LAYOUT_CONFIG_MATRIX.md) · [Validator 契约](../phase2/validator/README.md)

## 2. 采集、冻结和刷新 Temporal Profile

| 环节 | 收据和门禁 |
|---|---|
| 训练构建 | 用同版 Clang Temporal 插桩、目标 Resource Directory 内匹配的 Compiler-RT 及 ABI。ARM32 softfp 需核对实际 archive/member、DSO 的 profile sections、本地 runtime、loader 和 `LLVM_PROFILE_FILE`。保留训练和 Release 共同的源、生成头、ABI 和业务行为口径，以及插桩、marker 和训练专属选项的差异。 |
| 场景与 trace | 单线程作为已验证训练基线。每个场景至少在独立进程重复，用同一个业务起点和首个有效结果定义 Phase 0。校验输出、实际 DSO Build ID、marker 顺序和完整性、截断位置，导出逐场景 trace 和首帧前定义。缺阶段证据时标 UNKNOWN。 |
| 合并和名单 | 固定工具、输入次序、场景配比、reservoir、最大长度、线程数、剔除规则。保留 raw、indexed profile、`show`、离线 `order` 原件和实际传给 LLD 的派生名单 SHA256。FFmpeg 从原名单保序投影到可证明的完整 Release 名称。逐项保存剔除 marker、inline-only 及其他未入名单条目原因和分母。 |
| 刷新 | 源码/TU 路径/生成文件、目标/ABI、代码生成/LTO、profile schema 或工具、业务场景或 marker 版本变更时重做输入绑定、匹配和布局门禁。名单与对应输入身份共同发布。目标不匹配、profile 过期或门禁缺证时选择已批准的基线配置。显式调用者提供的名单或禁用开关应优先于项目默认选择。 |

已执行的 FFmpeg 收据使用 `llvm-profdata merge --num-threads=1 --temporal-profile-trace-reservoir-size=8 --temporal-profile-max-trace-length=4096 …`，接着 `llvm-profdata show --temporal-profile-traces --binary-ids …` 和 `llvm-profdata order …`。生产上限须通过逐场景长度、`seen`/保留 trace 数、marker 完整性及同序重复验证。既有 AutoFDO SampleProf 继续作为原 Release 代码生成和调用图来源。 [实测命令](evidence/3.2b1r/collect.log.txt) · [截断与多线程](PHASE3_2B1_REPORT.md) · [统一 Profile 设计](../phase1/UNIFIED_PROFILE_WORKFLOW.md)

## 3. 函数命名和跨构建身份

- **完整名字优先。** 对训练和 Release 记录编译器版本、`-funique-internal-linkage-names`、有效 `-fmacro-prefix-map`、逻辑 TU 路径及生成源路径。LLVM 22.1.8 以映射后的 module source filename 计算完整 MD5，无符号十进制后缀进入可修饰的内部函数名。参数类型和语言链接也需要相同。FFmpeg 将训练侧 `src/` 前缀移除，与冻结的 Release 对齐。单用 `-fdebug-prefix-map` 的这组探针保留了原内部名。 [源码与探针](IDENTITY_COMPATIBILITY_REPORT.md#名称及哈希机制)
- **名称、同源身份和可排序分列。** 完整名命中后再核对 TU、输入节与节内偏移，关联精确符号、Map、ELF、DWARF/IR。同址、ICF alias、弱定义、COMDAT 与重复局部名分别计数。Demangled Map 需用锁定 ET_REL 和最终地址补齐证据。ThinLTO promotion 要绑定原 bitcode、模块 hash、后端和最终 input section。clone、split、outline、GC/ICF 或独立定义被消除均需对应事件或实物证据。 [Validator v0b 输入](../phase2/validator/README.md#v0b-证据输入)
- **Root 只供筛查。** 多个不同 TU 同 Root 时保留原始全名与候选，未证实的一律留 UNKNOWN 或冲突。FFmpeg 的 `fill_decode_caches` 在 CAVLC/CABAC 各有独立定义，显式 E0/E1 命中所需 CAVLC 完整名，Native BP Root 路径的实际成员未确认。批准过的映射应绑定源/目标 hash 并逐项可重放。inline-only 结果保留缺少独立节的证据。 [Root 冲突收据](evidence/3.2b1r/root-collision.tsv)

## 4. 对照与 Validator 放行

固定同一 Release 输入开展最小对照。开关拼写以**实际 payload**为准。平台 22.1.8 的已验证用法是通过编译驱动传 `-Wl,--symbol-ordering-file=<orderfile>`、`-Wl,--call-graph-profile-sort=none` 或 `-Wl,--call-graph-profile-sort=cdsort`。现有等效参数须先做展开 argv 审计，BP 保持关闭。保留 missing-symbol 与歧义日志。 [冻结 E0/E1 命令](PHASE3_2B2B_E1_REPORT.md)

| 组 | 显式名单 | CDSort | 归因 |
|---|---|---|---|
| A1 | 无 | OFF | 禁用本次额外布局的对照。 |
| A2 | 无 | ON | 与 A1 比评估图驱动排序。 |
| E0 | 固定 Temporal 名单 | OFF | 与 A1 比验证名单命中、ISD、页足迹及纯显式排序代价。 |
| E1 | 同 E0 | ON | 与 E0 比看 residual 效果。与 A2 比验证显式排序叠加的增量价值。 |

运行冻结的 Validator v0，带同构建的 `elf/orderfile`、匹配 debug、Map、展开 argv、实际 linker 信息与日志。能绑定时补 `extended.lineage`、`phase0`、`cgprofile.resolution` 和 ARM 证据。

```bash
python3 -B Orderfile/research/phase2/validator/validate.py \
  --manifest "$manifest_file" --out "$empty_report_dir"
```

| 门禁 | 需要提交的判据 |
|---|---|
| 身份 / 阶段覆盖 | 原 90% 门限分别用于完整/Phase 0 的唯一精确名称和已知训练代码字节并集。先锁定排除项与分母。单列未知字节、唯一同源 TU 数/字节、未匹配条目、同名和 Root 冲突。产品阶段分母无法建立时，覆盖保持 UNKNOWN，等待补证。 |
| 生效与 ISD | 命中、live 可排序与已放置分别报告，同 ISD 可比对零反序，新告警和歧义逐项处理。跨 ISD、shared-section 和 ICF/GC 单列。产品实际节序以 Map/ELF 可证实范围为准。 |
| 页与图 | 固定 Phase 0 函数集合，按可执行 PT_LOAD 求 4 KiB/64 KiB VA 及文件区间并集。E1 的启动门禁使用 E0 同一集合。用同一个有向、正权、live 的同域节图计算边权、距离、热点页和关键边，图分母固定。ELF 图节、目标参数中有 CDSort、实际布局因果各需独立证据。 |
| 尺寸 / ABI / 正确性 | 固定 .text、padding、ELF/段对齐预算。区分 range/interworking thunk，保留 Count/Bytes 和对应 branch state/reloc。逐组比 unwind、版本符号、导出、依赖、加载和功能 oracle。以目标资源预算和重复链接收据签核，实机测量另立门禁。 |

Validator 退出码 0 代表分析完成。产品负责人需复核报告行、UNKNOWN 和冲突。 [报告字段](../phase2/validator/README.md#结果口径) · [FFmpeg 具体归因](RESIDUAL_CDSORT_ANALYSIS.md)

## 5. WebEngine 首次适配

1. **按实际交付 target 锁定。** 对选定的 ARMv7l 产品版本，确认 bundled LLD 或平台 LLD 的实际 payload。先查 GN 的 `chrome_pgo_phase`、`enable_call_graph_profile_sort` 等开关及已有名单接入点，再以展开 argv、对象和产物核实。 [LLD 能力分层](../phase1/LLD_VERSION_DIFF_MATRIX.md) · [配置矩阵](../phase1/TIZEN_LAYOUT_CONFIG_MATRIX.md)
2. **沿用已确认可用的名单。** 先做历史名单对同产品 ELF/Map 和本次对象的 Validator 对照。架构、版本、目标或 linkage/ThinLTO 配置缺失时标 UNKNOWN。确认不匹配时先修训练命名和目标绑定，再决定是否刷新。历史训练 app/fixture 身份未知时记录为 unknown/untrained，预登记可用 app 和确定性页面、独立留出场景。 [正确性](../phase1/WP1.2_CORRECTNESS.md) · [HQ 请求](../phase1/WEBENGINE_DATA_REQUEST.md)
3. **集成限在明确 target。** 优先复用 GN/包装的显式名单输入，必要时用版本化的目标级 profile manifest。在指定 DSO 的链接注入参数，将名单声明为构建依赖，核对关闭开关。按工具身份、target/架构、版本与链接模式匹配。显式参数优先，缺匹配 profile 时用原产品命令。专属名单禁止进入全局 clang.cfg。 [v1.2 设计](../../Tizen_LLVM_Orderfile_Design_CN_v1.2.md)
4. **另立产品门禁。** 先拿同输入的主机布局、ABI 和功能证据，批准后准备同源码与配置的匹配镜像。整包验证覆盖冷/暖启动、引擎代码映射 RSS/进程组 PSS、页错误、CPU 时间、业务性能、ELF/RPM/镜像体积、ABI、安全和稳定性。数据需来自实际目标、代表性训练/留出场景与签核的回退计划。 [分层门禁](../phase2/PHASE3_EXECUTION_PLAN.md) · [实机设计参考](PHASE3_L3_EXECUTION_PLAN.md)
