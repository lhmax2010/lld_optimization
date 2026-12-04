# Generic Orderfile Generation Core v1.1 · Phase 1 验证

> 下文记录 Phase 1 初始验证及原始实验。剩余的 P1-3 回执完整性问题已完成定点整改和回归，等待最终独立确认。Phase 2 继续 HOLD。 [P1 整改](P1_REMEDIATION.md) · [最终定点整改](FINAL_P1_REMEDIATION.md)

**PASS，停在 Phase 1，等待独立 Review。** 基线为 Standalone `29c0414f78dafceeaa00bbe2048be5bc23ba99db`，指南版 `30b2e571e881ceec32876ac61616a12fc97cfb82`。在独立 Git worktree 中开发，实验前检查共享主机负载、内存和磁盘。仅串行构建小型测试 DSO，复用留存 FFmpeg Profile 和 Release 闭包。 [中文指南](USER_GUIDE.md) · [Manifest 模板](MANIFEST.example.json)

| 对象 | LLVM BP | Google Clustering | 同对象 LLD 重放与功能 |
| --- | --- | --- | --- |
| 固定 FFmpeg `libavcodec.so.62` | 205/212（96.70%） | 205/212（96.70%） | 两组均放置 205 项。各组确认实际 DSO，72 帧 I420 与留存基线 oracle 一致。 |
| 原创双 TU `libroutecraft.so` | 6/6 | 6/6 | 两组均放置 6 项。两个训练输入及独立 holdout 通过。 |
| 改名 `survey-release.bin` | 6/6 | 6/6 | 同时更换源码、Training 和 Release 对象目录，两个策略及三个功能输入再次通过。 |

固定 FFmpeg 的 LLVM BP 与 Google 都从同组真 Temporal 输入执行 Generic 与冻结 Standalone Generation。native、Release 名单、逐项身份行和 merge SHA 分别字节一致。Core 同时验证了独立 profraw 和有完整来源的合并 profdata。3 个身份缺训练侧独立函数范围、4 个缺 Release 侧范围，显式排除理由保持一致。按训练 ELF 已知字节并集计算覆盖为 151,195/152,189 B（99.35%）。两种重放实物的静态页数均为 49→26（4 KiB）和 8→2（64 KiB），运行性能未测量。 [FFmpeg 复算回执](evidence/FFMPEG_PARITY.json) · [对照及实际名单 SHA](evidence/COMPARISON.tsv)

原创项目的两个 TU 都包含同名内部函数，以准确的局部 linkage 和 TU 区分。两个独立训练进程分别走 east 和 west 路线，固定功能值为 `19`、`36`。未采集的 holdout 使用新输入，输出 `46 34`。两个命名配置均实测 192/192 B 的已知训练字节覆盖。在同一次配置内，两个策略消费相同的 trace 及权重；不同命名配置的本地符号 hash 可随源码路径变化。 [双 TU 和改名回执](evidence/TWO_TU_VALIDATION.json)

13 项留存真实资产检查及 2 项歧义夹具通过。覆盖错误 ELF 和 Profile Build ID、错误逻辑 TU 与源文件证据、错误 Map、重复 Profile、名单和 ELF 修改及同输入重新生成后拒绝旧候选。歧义夹具覆盖同名多范围及共享地址。重新链接后恢复通过。归档含实际生成的 Release 名单、SHA 与脱敏回执。 [负向及恢复测试](evidence/NEGATIVE_TESTS.json)

## 后续适配与开放事项

- 多 DSO 阶段先按 Build ID 独立分流、merge、绑定及重放，增加多库同时加载的依赖锁与错误分组测试。单库阶段的进程边界保持不变。
- EFL 适配先选一个最小用户态 DSO，把 Meson/Ninja 的编译数据库与 depfile 转为同一 TU 证据，再验证两次构建的路径和内部名语义，随后才扩大到完整组件。
- ARM 适配先验证 ELF32/Thumb 地址规则、软硬浮点 ABI、编译器 runtime 和单库 Map 重放，再增加 thunk 连续性与 Unwind 门禁。
- 当前仅覆盖有完整符号表的单一 x86_64 DSO、LLD Map、无 ThinLTO 的原始对象和 Make depfile 主源证据。分离 debuginfo、archive 成员、多 DSO、跨构建路径稳定性及完整的 Unwind 验证待后续评审。源 provenance 来自调用方锁，Core 核验可读内容、Build ID、轨迹及 SHA。
