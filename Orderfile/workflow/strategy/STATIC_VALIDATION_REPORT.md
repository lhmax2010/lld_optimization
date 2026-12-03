# 固定 ARMv7l Release 静态验证

五个新候选各两次真实链接，ELF、Map、依赖和日志按组一致，无链接诊断。A1/A2/E0/E1/H1 复用并核验冻结 ELF/Map。保留 4,564 个输入节、87 条调用边和总权重 1,306。新名单均通过 Validator 精确匹配，Map 与 ELF 核实每一名落到预期节及实际前缀。 [G0](evidence/EXTENDED_POC_G0.json) · [链接回执](evidence/results.json)

十组均满足 ABI、动态依赖、符号版本、4,564 节有效 ARM Unwind、22 个 interworking Thunk / 264 B、0 个 range-only Thunk 门禁。`.text` 最大为 A1 的 3,372,792 B，最小为 S0/S1 的 3,372,712 B。各组 QEMU 重跑 142 帧，合计 **1,420** 帧 I420 校验。 [量化 TSV](STRATEGY_COMPARISON.tsv) · [逐帧原值](evidence/oracle-frames.tsv)

新候选均未同时达到 39/4 启动页和 H1 的 **34,894.88 B** 固定图距离。A2 的图距离 **33,781.35 B** 为最低，训练启动页为 90/20。
