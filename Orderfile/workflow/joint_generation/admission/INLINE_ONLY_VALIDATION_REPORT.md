# Release DWARF Inline-only Validation

| 训练 | 库 | 缺 Release 独立范围的身份 | A-DEF 同名、同 TU 内联候选 | 正式回执 |
| --- | --- | ---: | ---: | ---: |
| C_E | avcodec | 9 | 9 | 0 |
| C_E | avformat | 5 | 5 | 0 |
| C_E | avutil | 1 | 1 | 0 |
| C_U | avcodec | 13 | 13 | 0 |
| C_U | avformat | 22 | 22 | 0 |
| C_U | avutil | 10 | 10 | 0 |

在锁定的 A-DEF RPM debug ELF 上逐项复核真实 DWARF。候选的完整身份、origin CU/TU 与训练证据对齐。正式回执还要求独立核验过的 reference ELF/debug ELF、付诸 Map 的调用者输入节、实际范围全落在调用者内、无同名独立可排序定义。当前缺三库 reference Map 和部署等价证据，60 项都保持 BLOCKED。另有 C_U avcodec 两个身份存在 Release 同名范围而缺独立训练范围，应单独在 C_U 的 Map 中确认训练内联证据。 [逐库回执](REAL_REMEDIATION.json)

`validator-inline-only-v1` 由生产入口重新读 DWARF、ET_REL、Map 计算。关键字段包括 DSO、两侧 Build ID、Release ELF/debug/Map SHA256、精确 linkage、origin TU、DIE 引用、内联 ranges、调用者和 Map 输入节。合成测试验证同 TU 的真范围能生成回执，错误 TU 或超出调用者 Map 范围会拒绝。通过的 inline-only 项先参加排序，之后才在 Release 投影记录移除原因。
