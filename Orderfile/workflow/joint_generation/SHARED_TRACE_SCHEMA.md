# 共享 Trace 与输入清单 v1

`joint-trace-v1` JSON Lines 一行封装一个 **run × process × DSO** 观测。一个 M6 Entry 源文件对应一个进程的封口输出。三库各自保存同一源文件 SHA256 与从进程序列筛出的事件，序号可有间隔。同一构建 ID 不可对应多个 provider。不同进程和 DSO 不拼接。

| 字段 | 语义 |
|---|---|
| `schema, trace_id, classification` | 模式版本、唯一标识、`REAL_SHARED_INPUT` 或 `SYNTHETIC_TEST_FIXTURE`。 |
| `collector, semantic_type, training_config` | M6 Entry 返回 PC 的首次观测或 LLVM IR Temporal 的首次观测，附采集配置族。 |
| `scenario, run, process, thread, phase, thread_provenance` | 外部配置提供的稳定标识。Runtime 缺失项写 `NOT_RECORDED`，存在但无法解释写 `UNKNOWN`。事件线程有证据时另保存。 |
| `dso, build_id, load_bias` | DSO 角色、实际采集 provider 身份及可用 load bias。 |
| `weight, weight_provenance` | M6 控制器每个进程列表权重 1，联合方案显式写 `DECLARED_EXPERIMENT_WEIGHT`。Temporal 权重来自 LLVM Profile。权重与频度计数分开。 |
| `completeness, provenance` | 源 SHA256、固定 M6 commit、封口/丢失/未解析/late 状态、声明的非目标 provider 观测量。JSONL 转交另记录交换文件 SHA256。 |
| `events` | 源次序、ELF-relative return PC、调用范围 probe、PT_LOAD 文件偏移，或真实 IRPGO 全名。函数候选及映射证据附在各事件。Temporal 无地址字段填 `NOT_RECORDED`。 |

Tier 1 adapter 从 `M6_ENTRY_TSV` 复用已固定的 `entry_trace`、`inspect_elf` 和 `file_spans`。Tier 2 用 `JOINT_TRACE_JSONL` 接收上述结构，每文件仍限一个进程的三库，并以冻结训练 ELF 复核地址和符号候选。完整 JSONL 尚待共享方确认。 [源码审查](M6_ASSET_REVIEW.md)

`joint-manifest-v1` 需要 `m6_commit`、`arm`、`classification`、`training`、`release`。两组 build 各含 `configuration_id, source_commit, target, abi, build_recipe_sha256, toolchain_sha256, compile_profile_sha256, providers`。Training 另含 `family`，可附每 DSO 的 `profile_tus` 字典，将原始 IRPGO 源串映射至经共享确认的逻辑 TU。Release 三库在九臂中的共同闭包应由双方签定。每个 artifact 以 `{path, sha256}` 指定，路径仅用于本地受控读取。

Entry 用 `runs`，每项至少含 `id, format, input, classification, weight, weight_provenance`，可声明 `non_target_build_ids`。未知非目标 ID 拒绝。J4/J6 的 AutoFDO 编译 Profile 哈希须与目标 Release 一致；J3/J5 的采集配置字段显式写 `NOT_APPLICABLE`。J7 用 `native_inputs`，按三库列出 `input, format, origin=NATIVE_LLVM_TEMPORAL, synthetic_profile=false, classification, trace_origins`。索引 Profile 需为每条保留 trace 提供边界和顺序清单，且 Build ID 与唯一 DSO 相符。缺失项、截断、配置冲突或未见 provider 保持 BLOCKED。 [身份清单](SHARED_IDENTITY_SCHEMA.md)
