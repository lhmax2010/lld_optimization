# Training Identity Admission

`VERIFIED_DEBUG_ELF_DWARF_TU` 仅用于 C_E/C_A。先核对固定 ELF、debug ELF 的 SHA 及相同 GNU Build ID，再以唯一正大小 STT_FUNC 和执行节范围锁定 Entry 地址。DWARF 递归解析 abstract origin、specification、具体函数范围、CU 及精确 linkage。对未写 linkage 属性的 C DIE，只接受无改写的 C 拼写，同时仍要求完全匹配的 ELF 符号、范围与逻辑 TU。原构建根和实际 RPM debuginfo 重写根均经固定输入核对；路径相对于其根精确匹配，禁止 basename 或 root-symbol 回退。不同范围、缺失 TU 或同个逻辑身份映射多个训练 ELF 范围时阻塞。Release 仍需 ET_REL + Map + ELF + TU，且核对与参考 ELF 匹配的调试信息。

| 训练 | 库 | 已验证训练身份 / 观察身份 | 已知训练字节 / 已验证 | 已验证带前缀 Profile 身份 |
| --- | --- | ---: | ---: | ---: |
| C_A | avcodec | 265/265 | 249,122/249,122 | 不适用 |
| C_A | avformat | 171/171 | 106,512/106,512 | 不适用 |
| C_A | avutil | 185/185 | 44,572/44,572 | 不适用 |
| C_E | avcodec | 255/255 | 234,772/234,772 | 不适用 |
| C_E | avformat | 176/176 | 105,416/105,416 | 不适用 |
| C_E | avutil | 184/184 | 39,820/39,820 | 不适用 |
| C_U | avcodec | BLOCKED，257 个观察身份 | UNKNOWN | 96/96 |
| C_U | avformat | BLOCKED，196 个观察身份 | UNKNOWN | 116/116 |
| C_U | avutil | BLOCKED，195 个观察身份 | UNKNOWN | 44/44 |

字节分母按训练 ELF 已观测函数范围并集计算。C_E/C_A 每个库的训练侧字节核验为 100%。C_U 的 256 个带源码前缀的完整 IRPGO 名与 DWARF CU/TU 对应，另有 392 个无前缀全局身份，仍需常规精确证据。此轮三组 A-DEF 可排序身份严格准入数仍为 0。既有真正的同名 ELF 诊断覆盖率仍见原始统计。 [训练覆盖](TRAINING_IDENTITY_COVERAGE.tsv) · [逐身份哈希](TRAINING_IDENTITY_MAPPING.tsv) · [此前同名诊断](COVERAGE.tsv)

C_U 同时包含 bare Entry hook 和 native IR Temporal 插桩，是 M6 combined 构建。它与 v0.1 的纯 Temporal 构建分开归档。J7 从真实的十轮三库 profraw 生成，保留独立来源和哈希，不采用原 199 条名单。
