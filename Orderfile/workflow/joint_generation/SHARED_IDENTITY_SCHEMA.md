# 共享函数身份与 Release 绑定

每个 provider 包含 `build_id, elf, map, objects`，剥离 ELF 可另提供同 Build ID 的 `symbols`。对象为 `{path,sha256,map_object,tu}`。真实 C_E/C_A 训练 provider 可以声明
`identity_evidence=VERIFIED_DEBUG_ELF_DWARF_TU`，以已哈希且匹配 Build ID 的 ELF/debug ELF、唯一
STT_FUNC、具体 DWARF 范围和精确 CU/TU 绑定替代已删除 Map/ET_REL。其余 provider 仍需要 ET_REL/Map。Map label 原样使用，包含 archive member 时应提供对应 member 的 ET_REL。TU 是跨两个受控构建预先商定的逻辑源 ID。训练与 Release 的源码 revision、目标和 ABI 必须一致。

1. 将 Entry probe 关联到所有覆盖它的正大小函数范围。同址同大小的拼写作为 aliases，重叠的不同范围保留为一对多并标记歧义。Temporal 保留 LLVM 完整 Profile 名，显式源前缀仅通过共享 `profile_tus` 对照。
2. 复用现有 `rank_evidence` 和 Validator Map 解析。证明正大小 ET_REL 函数、Map 输入节、最终 ELF 虚拟范围及相同来源 TU。完整名字和范围均须匹配。多个别名只有证明绑定同一 Release 节、偏移、大小及 TU 后，才选一个确定拼写。多个不同 Release 范围作为候选列表保留，阻止生成。
3. 真实模式在已通过部署等价核验的 Release ELF/debug/Map 上生成 `validator-inline-only-v1`。
回执绑定 DSO、训练与 reference Release Build ID、Release Map/ELF/debug SHA、精确 linkage
和 origin TU。每个实例记录真实 DWARF range、origin DIE 和已由 ET_REL/Map/ELF 验证的调用者节。
同名独立可排序定义或范围歧义时不排除。Native Temporal 还须逐个校验完整 IRPGO 名前缀。
4. `llvm.*` 以原名进入 `LLVM_ENDPOINT_DIAGNOSTIC`；候选范围与反查结果保持可见。任何未解释的身份、歧义或不完整序列均保留证据并阻止产出，工具链缺陷在来源侧定位。生成时只对已绑定的重复键做首次去重，原序列保存在 JSONL。

每组生成 `Identity_Mapping.tsv` 和 `Unmatched_And_Ambiguous.tsv`。覆盖统计包含事件分类、训练已知代码字节并集、已绑定字节并集、未知大小事件数及共享 Release 输入节的名单项。各 DSO 分别计量，重叠字节只计一次。符号身份已确认仍须由实际链接和 Map 证明布局生效。实际生产覆盖门禁由双方 G0 确认，当前工具对任何未解释身份采用严格失败策略。

真实排序先保留完整训练身份及经证实的 inline-only 项，再以完全相同的规则投影至 Release。见 [真实准入](admission/REAL_ASSET_ADMISSION_REPORT.md)。
