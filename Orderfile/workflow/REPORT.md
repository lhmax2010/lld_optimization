# FFmpeg LLVM Orderfile Generation Workflow v0.1 · 验收

**PASS_WITH_OPEN_ISSUES，v0.1 已冻结。** 保留的实验从 FFmpeg 8.0.1 ARMv7l 源码重编 93 个 Temporal C TU，复用 17 个未插桩 ARM/NEON 汇编对象。AUD（100 帧）和 SVA（17 帧）各采集两次，共 4 份新 profraw。同场景重放、profile merge 与 llvm-profdata order 校验通过。CABAC 留出输入用于 Release 功能 oracle。归档包含分阶段回执，完整 `run.sh` 入口日志缺少可归档原件。 [训练回执](llvm/evidence/profile-receipt.json) · [v0.2 TODO](V0.2_TODO.md)

新生成的 `ffmpeg.order` 含 **199/203** 个唯一精确名，首帧前覆盖 **158/162**。197 项由本轮训练 ET_REL 与冻结 Release ET_REL 直接确认同 TU，2 项有精确 Release 绑定且训练 TU 保持 UNKNOWN。排除 4 个阶段 marker、4 个已证实只有 Release 内联实例的名字。完整与首帧前已知训练字节覆盖均超过 99%。 [实际名单](ffmpeg.order) · [逐项身份](llvm/evidence/symbol-identity.tsv)

| 组 | 启动 VA 页 4/64 KiB | 87 条固定边的加权中点距离（B） | .text（B） |
|---|---:|---:|---:|
| A1 · 新链接 | 84/20 | 150,991.75 | 3,372,792 |
| A2 · 原产物经哈希核验 | 90/20 | 33,781.35 | 3,372,792 |
| E0 · 新名单 | 39/4 | 214,301.98 | 3,372,744 |
| E1 · 新名单 + CDSort | **39/4** | **39,035.61** | **3,372,728** |

所有百分比均为固定输入下的**静态布局指标**。距离采用 87 条冻结调用边的加权中点口径。实机性能为 **UNKNOWN**。 [量化 TSV](LLVM_ORDERFILE_COMPARISON.tsv)

- **Orderfile 独立贡献（E0 对 A1）**。4 KiB 启动页减少 **53.57%**，64 KiB 减少 **80%**，调用距离增加 **41.93%**。
- **CDSort 独立贡献（A2 对 A1）**。调用距离减少 **77.63%**。
- **组合（E1 对 A1）**。4 KiB 启动页减少 **53.57%**，64 KiB 减少 **80%**，调用距离减少 **74.15%**。相比只启用 CDSort 的 A2，E1 调用距离增加 **15.55%**。相比纯 Orderfile 的 E0，E1 调用距离减少 **81.78%**，启动页保持 **39/4**。

E0/E1 使用新采集生成的名单，ELF 和 Map 均与原组字节一致。各组 22 个 thunk、264 B，ABI 与 4,564 个节的有效 unwind 校验通过。新链接 A1/E0/E1 各 142 帧 QEMU I420 全匹配，共 **426 帧**。基线使用名单作 Validator 探针，两个优化组均绑定并按序放置 199 节。本次冻结整改使用现有回执和离线门禁测试。 [链接回执](llvm/evidence/release-results.json) · [阶段校验](llvm/evidence/verification.json)
