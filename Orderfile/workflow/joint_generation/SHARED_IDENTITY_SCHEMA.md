# 共享函数身份与 Release 绑定

每个 provider 包含 `build_id, elf, map, objects`，剥离 ELF 可另提供同 Build ID 的 `symbols`。对象为 `{path,sha256,map_object,tu}`。Map label 原样使用，包含 archive member 时应提供对应 member 的 ET_REL。TU 是跨两个受控构建预先商定的逻辑源 ID。训练与 Release 的源码 revision、目标和 ABI 必须一致。

1. 将 Entry probe 关联到所有覆盖它的正大小函数范围。同址同大小的拼写作为 aliases，重叠的不同范围保留为一对多并标记歧义。Temporal 保留 LLVM 完整 Profile 名，显式源前缀仅通过共享 `profile_tus` 对照。
2. 复用现有 `rank_evidence` 和 Validator Map 解析。证明正大小 ET_REL 函数、Map 输入节、最终 ELF 虚拟范围及相同来源 TU。完整名字和范围均须匹配。多个别名只有证明绑定同一 Release 节、偏移、大小及 TU 后，才选一个确定拼写。多个不同 Release 范围作为候选列表保留，阻止生成。
3. 可读取已核验的 `validator-inline-only-v1` 证明，字段包含 `dso, training_build_id, release_build_id, release_map_sha256, release_elf_sha256, linkage_name, origin_tu, release_caller, caller_map_section, inline_start_va, inline_end_va, dwarf_evidence` 和 `verdict=VERIFIED_INLINE_ONLY`。由共享方独立核验 DWARF，adapter 核查引用哈希及调用者的 ET_REL/Map/ELF 范围。时序记录没有独立训练符号时还需精确的 `profile_identity` 和已知来源 TU。缺失符号或名字简化本身都不能证明内联。
4. `llvm.*` 以原名进入 `LLVM_ENDPOINT_DIAGNOSTIC`；候选范围与反查结果保持可见。任何未解释的身份、歧义或不完整序列均保留证据并阻止产出，工具链缺陷在来源侧定位。生成时只对已绑定的重复键做首次去重，原序列保存在 JSONL。

每组生成 `Identity_Mapping.tsv` 和 `Unmatched_And_Ambiguous.tsv`。覆盖统计包含事件分类、训练已知代码字节并集、已绑定字节并集、未知大小事件数及共享 Release 输入节的名单项。各 DSO 分别计量，重叠字节只计一次。符号身份已确认仍须由实际链接和 Map 证明布局生效。实际生产覆盖门禁由双方 G0 确认，当前工具对任何未解释身份采用严格失败策略。
