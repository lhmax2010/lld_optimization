# J0–J8 联合验证的 Generation 准入

| 臂 | 输入 | 名单生成 |
|---|---|---|
| J3 | `ENTRY_NON_AUTOFDO` 的独立 M6 序列 | Chromium Clustering，`size_map=None` |
| J4 | `ENTRY_AUTOFDO` 的独立 M6 序列 | Chromium Clustering，`size_map=None` |
| J5 | 与 J3 同源同权重、同身份投影 | LLVM Offline BP，`TRACE_ONLY_SYNTHETIC` |
| J6 | 与 J4 同源同权重、同身份投影 | LLVM Offline BP，`TRACE_ONLY_SYNTHETIC` |
| J7 | M6 对应的真实 Native Temporal profraw/profdata | 每 DSO 原生 merge/order |

对每条 Entry 序列先保留原始独立边界，再以同一版本和相同输入配置计算可绑定的 Release 身份。J5/J6 利用实际观察顺序构造仅供离线排序的辅助承载 Profile，函数记录中的占位计数不是实测计数。提供完整 profile 名和确定的 LLVM 低 64 位 MD5 GUID，拒绝不可无损编码和哈希冲突。LLVM 实际导出再导入必须保持输入序列、权重、边界和集合；两轮生成需字节一致。辅助 Profile 仅存在于一次生成的临时目录，允许的消费者限于 `llvm-profdata merge/show/order`，禁止 Clang PGO、AutoFDO 或 LLD 的 `--irpgo-profile`。

J7 先核对 native Profile 的单一 DSO Build ID、外部 trace 来源顺序、reservoir 和 trace 数，merge 后再校验三类信息。由真实 Profile 执行 `llvm-profdata order`，然后通过相同身份门禁投影到 Release 名。工具入口独立于 v0.1 的 199 名身份、固定 158/87 分母和历史字节回归。v0.1 入口及全部门禁原样保留。

## 共享 G0 所需输入

1. 针对 J3/J5、J4/J6 的配对采集清单。提供两种训练配置对应的逐次场景、进程及采集起止证据，每个目标 DSO 的实际 Build ID 和原始 JSONL 或完整 M6 Entry TSV。明确外部 provider、late/dropped/unresolved 和权重政策。
2. 三库训练与 Release 的 ELF、同 Build ID 符号表、完整 LLD Map、ET_REL 或实际提取的 archive member。提供路径标签与逻辑 TU 对照、实际 compiler/LLD/构建 recipe、编译 Profile SHA256、ABI/ISA 及任何已核验内联证据。
3. J7 各 DSO 的真实 Profile、产生 Profile 的 M6 Temporal 构建及其原始 Profile/分割来源说明。优先逐份 profraw。若仅有 merged profdata，需证明其独立 trace 边界、保留数量、来源顺序和 Build ID。
4. 双方确认同一目标 Release 闭包、实际 CDSort argv 与输入 CGProfile、Orderfile 选项及异常符号准入。预登记采集场景、因子对照、统计方法和板端检查。Generation 产物须和 AutoFDO 侧批准的共同输入逐项核对。

成功后，每组输出三份 `libav*.order`、生成器 commit 与参数、源 trace 和重复名单哈希、Build Manifest、逐项身份和未匹配/歧义 TSV。每库 LLD 料为 `--symbol-ordering-file=<本库名单>`，不更改 CDSort 配置。真实 J0/J1/J2/J8、J0–J8 重链接、板测与统计由 AutoFDO 侧执行。
