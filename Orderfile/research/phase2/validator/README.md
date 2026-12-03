# Orderfile Validator v0

> 公开归档版。证据范围见[归档说明](../../../PUBLIC_ARCHIVE.md)。

Python 3.11+ 标准库。工具只读取已存在的 Orderfile、常规 ELF32/64、LLD ELF text map、已展开的 linker argv 和可选日志。CLI 不调用 linker，也不重建输入。

```bash
python3 -B Orderfile/research/phase2/validator/validate.py \
  --manifest Orderfile/research/phase2/evidence/v0a/native.B/manifest.json \
  --out /tmp/orderfile-native-B-replay
```

输出目录必须新建或为空。成功读取并报告返回 0；空名单、错误身份/哈希、非法 ELF 或输入格式返回 2。返回 0 表示完成分析，报告里的 UNKNOWN、反序或冲突仍须按目标验收规则处理。

## Manifest 契约

- `schema: 1`、`link_id`、`linker_profile.id` 必需。每个 `inputs` 条目提供 `path` 和 `sha256`。必需角色 `elf` 和 `orderfile`。可选 `debuginfo`、`map`、`argv`、`link_log`、`layout_evidence`、`linker`、`linker_version`、`linker_help`。路径相对 manifest，也可引用绝对档案路径。报告记录输入及 manifest 的 hash。
- 可指定 `target.machine`、`target.build_id`。配对 debug 用匹配 GNU Build ID 或 debuglink CRC 验证；两者可核时均验证。最终 ELF 无 Build ID 的保留小夹具仍可用固定原件哈希做分析。缺符号表或只保留 dynsym 时，未见的本地符号保持 UNKNOWN。
- `argv` 支持每行一参数，或 JSON 字符串数组、对象的 `argv` 字段。应交付捕获的完整 **ld.lld 参数**，不追加 executable 名，嵌套 response file 应在收据生成时展开。工具看到残留 `@file`、`-Wl,` 或 `-Xlinker` 时把配置标为 UNKNOWN。通过 `argv_cwd` 绑定相对的原 Orderfile/map/输出 ELF 路径。最终目标若已移动，不能仅凭 basename 将其声明为 argv 绑定。
- 平台专属语义 `tizen-llvm-22.1.8-de305f2` 绑定到已存档 payload hash。其他 linker 的 capability profile 可依据对应 payload 的 version/help 输入报告明确列出的 CLI 功能，未知语义保持 UNKNOWN。帮助、显式/推导配置和生效是独立字段。默认 CDSort 或某地址次序不能单独证明 graph 实际参与。

## 结果口径

| 输出 | 含义 |
|---|---|
| `report.json` | `DIRECT` 用于带来源的 ELF/map/日志/argv 记录；`DERIVED` 用于可复核的分组、默认值、地址换算、显式 rank 与聚合；缺证据时 `UNKNOWN`。`N` 为去重的非注释名，`M` 为最终符号表可见的精确定义，`O` 为已绑定名单和可信 ISD 的唯一可排序项，`U` 为未能定性项。有效率单报下界和证据，零观测不等同零生效。 |
| `entries.tsv` | 每个唯一条目含首行、重复行、所有精确候选及实际诊断。只识别字节级精确名称。LTO 名的已有精确后缀能命中，未实现选取跨构建映射。共享地址只标 `COLOCATED_ADDRESS`；ICF 代表需要独立折叠诊断和唯一 map row。 |
| ISD 符合度 | 同一输出节和 ISD 的已知 section 依名单首个 rank 比较。相同 rank、相同地址和跨 ISD 各自计数。普通 map 没有 ISD 编号。可选 `layout_evidence` 为带 `map_sha256` 的 JSON。显式 `isds` 项要求 `map_row`、`isd`、`reference`。无 SECTIONS 情形要求经审核 `script_state: no_sections`、引用、以及每个 `positional_inputs` 的 argv token 和 manifest role。仅对锁定平台语义、完整参数、无显式脚本、位置输入可验为 ELF/bitcode 的默认执行输出节推导。ET_REL 与 `.init` / `.fini` 不进比较。 |
| Page footprint | 最终 executable PT_LOAD 的文件背书区，以及唯一精确匹配、已知正大小的函数范围，分别求半开区间并集。通过 executable PT_LOAD 映射到文件偏移，输出 4 KiB / 64 KiB 的 VA 页和文件页。地址/范围去重；未完全映射时文件页保留已知数和 UNKNOWN。它描述静态 footprint；运行时 fault、驻留、阶段访问与 BP 内部代理另需证据。 |

实际 map 若去掉名字或重排格式，或命中 section 只能靠地址猜测，工具保留布局 UNKNOWN。省略 manifest 的 `extended` 字段时沿用 v0a 输出。保留的 v0a 基线不变。

## v0b 证据输入

`extended` 是可选对象。输入文件统一通过 `inputs` 角色引用并校验 SHA256。审阅收据应来自同一场景的原始记录，并在 `scope` 或引用中区分真实数据和派生夹具。

| 配置 | 所需证据及输出 |
|---|---|
| `lineage` | `PROMOTION` 需原始 bitcode 的 `module_role`、由其只读导出的文本 `ir_role`、实际 argv、源 `source`、精确 `target` 及 `backend_label`。验证源为局部定义，计算实际 ModuleHash 后缀并核对最终 ELF/map。其他 `CLONE`、`INTERNALIZED`、`OUTLINED_HELPER`、`SPLIT_FRAGMENT` 需 `event_role/event_index`，收据绑定 `elf_sha256/map_sha256` 且逐项带源、目标、目标地址、map row 与来源角色。关联仅作报告，消费名单不自动改写。 |
| `gc_inputs`、`icf_inputs`、`retention_events` | 前两者给出 `role/linker_label`。GC 以真实 `removing unused section` 诊断加原始 ET_REL 特定节和定义判定，结果指该输入实例。ICF alias 需要明确的折叠诊断、原始符号与代表 map row，只有同址时保持折叠原因 UNKNOWN。显式 retention event 可报告 `FULLY_INLINED`、`COMDAT_DISCARDED`、`NOT_EXTRACTED`、`SCRIPT_DISCARDED`，要求原始输入角色与事件引用。最终 dynsym 的 UND 独立于链接时解析。 |
| `phase0.receipt` | 给出 `reference_elf`、可选 `reference_debug`、`reference_sha256/elf_sha256`、`complete`、逐项 `source/address`。同一 ELF 可用精确名和地址相连，跨构建需引用可信 `PHASE_IDENTITY` 事件并核对源地址及目标地址/节。训练范围分母及已覆盖范围分别并集，别名和地址重叠去重。最终可排序节字节另算并集。分母不完整时比例为 UNKNOWN，具备完整分母时可以报告可证实的覆盖下界。 |
| `cgprofile` | 每份数据指定 `id/objects`，可选 `final_elf` 读取最终 dynsym。解析 ET_REL 的 CGProfile、REL/RELA/22.1.8 CREL 权重和 2:1 重定位，核对原生 producer 的成对记录偏移。无图、格式错误、仅有 bitcode 分列。可选 `resolution` 收据必须绑定本次 `elf/map/argv` 及全部对象 SHA256，逐节点以对象角色和符号索引表明状态及 canonical map row。折叠输入如需转换需匹配 ICF 诊断。合并有向 canonical pair 后将零权、自边、跨输出、跨 ISD、ISD UNKNOWN 分开。实际 CDSort 排位仍需独立证据。 |
| `arm_layout.receipt` | 可选。以与 ELF SHA 匹配的已审阅参数验证 ARM32 ISD 中插阈值和直接 STT_FUNC 分支的 range/interworking 约束。模型和实际 thunk 归因分开，未知标 UNKNOWN。 |

Extended 输出在 v0a 三种报告中补有逐条 provenance，再写 `cgprofile.tsv` 和 `phase0.tsv`。BP 仅检查配置合法性和已知优先级。ABI、物理缺页、实际 CDSort 排名、未保存的 transform 原因和 BP 成员重放超出当前证据范围。

## 重放验收

```bash
python3 -B Orderfile/research/phase2/validator/run_acceptance.py \
  --out Orderfile/research/phase2/evidence/v0a-replay
```

重放使用保留的 ARM probe、FFmpeg ELF/debug 文件和同目录平台 version/help 回执。可用 `--probe`、`--libs`、`--linker` 指定档案位置。测试含已产出的链接实物与清楚标注的派生文本。单个 manifest 的 JSON/TSV/Markdown 已独立重跑两次并逐字节对照。[验收报告](../VALIDATOR_V0A_REPORT.md) · [测试明细](../evidence/v0a/TEST_RESULTS.md)

Extended 套件先重新执行完整 v0a 套件，再用原 manifest 核对归档哈希。后续验证 v0b 并生成单独的重放清单。

```bash
python3 -B Orderfile/research/phase2/validator/run_extended_acceptance.py \
  --out /tmp/orderfile-v0b-replay
```

[Validator v0 整体验收](../VALIDATOR_V0_REPORT.md) · [v0b 回归结果](../evidence/v0b/TEST_RESULTS.md)
