# FFmpeg LLVM Orderfile PoC · 验收

**PASS。** 从 FFmpeg 8.0.1 ARMv7l 源码重编 93 个 Temporal C TU，复用 17 个未插桩 ARM/NEON 汇编对象。AUD（100 帧）和 SVA（17 帧）各采集两次，得到 4 份新 profraw。同场景重放、真实 profile merge 与 llvm-profdata order 校验通过。CABAC 输入只用于 Release 功能 oracle。 [训练回执](llvm/evidence/profile-receipt.json)

新生成的 `ffmpeg.order` 含 **199/203** 个唯一精确名，首帧前覆盖 **158/162**。197 项由本轮训练 ET_REL 与冻结 Release ET_REL 直接确认同 TU，2 项有精确 Release 绑定且训练 TU 保持 UNKNOWN。排除 4 个阶段 marker、4 个已证实只有 Release 内联实例的名字。完整与首帧前已知训练字节覆盖均超过 99%。 [实际名单](ffmpeg.order) · [逐项身份](llvm/evidence/symbol-identity.tsv)

| 组 | 启动 VA 页 4/64 KiB | 87 条固定边的加权中点距离（B） | .text（B） |
|---|---:|---:|---:|
| A1 · 新链接 | 84/20 | 150,991.75 | 3,372,792 |
| A2 · 原产物经哈希核验 | 90/20 | 33,781.35 | 3,372,792 |
| E0 · 新名单 | 39/4 | 214,301.98 | 3,372,744 |
| E1 · 新名单 + CDSort | **39/4** | **39,035.61** | **3,372,728** |

E0/E1 直接消费新采集生成的名单，ELF 和 Map 均与原组字节一致。E1 较 A1 的静态图距离降低 **74.15%**，较 E0 降低 **81.78%**。各组 22 个 thunk、264 B，ABI 与 4,564 个节的有效 unwind 校验通过。新链接 A1/E0/E1 各 142 帧 QEMU I420 全匹配，共 **426 帧**。基线使用名单作 Validator 探针，两个优化组实际绑定并按序放置 199 节。实机运行收益为 **UNKNOWN**。 [量化 TSV](LLVM_ORDERFILE_COMPARISON.tsv) · [链接回执](llvm/evidence/release-results.json) · [测试](llvm/evidence/verification.json)
