# LLVM 代码布局后续研究路线

Phase 3.3a 的决策基于冻结的 FFmpeg ARMv7l 四组对照。**近期可交付路径为原生显式名单与 CDSort，以及已冻结的 Validator v0。** 以下给出研究优先级和重新申请准入所需的最小证据。F0、BP Replay、实机 A/B 保持 HOLD。 [阶段总结](PHASE3_SUMMARY.md) · [应用指南](LLVM_ORDERFILE_APPLICATION_GUIDE.md)

## E1 的能力边界

LLVM 22.1.8 的 LLD 先从全图求 CDSort 排位，再由 Writer 用显式节优先级覆盖相应排名，最终按 ISD 应用。E1 使 FFmpeg 的 199 节前缀和 39/4（4/64 KiB）固定启动页与 E0 一致。残余 4,365 节是 A2 次序去掉固定节后的投影。这是该次保留对象与默认 ISD 的产物结果。实际链接脚本、ARM32 分支范围、中插策略、对齐和最终节保留均影响落地。 [CallGraphSort.cpp:280–345](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/CallGraphSort.cpp#L280-L345) · [Writer.cpp:1101–1262](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Writer.cpp#L1101-L1262) · [节序投影](evidence/3.2b2b/section-projection.json)

固定前缀使 O–O 的 48 条边、权重 486 的距离相对 E0 完全固定。E1−E0 的全局平均改善为 175,266.37 B，其中边界跨区贡献 129,852.47 B，R–R 贡献 45,413.90 B。相对 A2，边界跨区增加的 11,163.17 B 是最大残差。全图净增加 5,254.26 B。最高权重 CABAC 边在 E1 的双中心距离为 31,948 B，夹在 E0 的 20,612 B 与 A2 的 63,140 B 之间。起点距离给出另一趋势，实际性能仍需 L3。 [边类权重和三种距离](RESIDUAL_CDSORT_ANALYSIS.md) · [实机门禁](PHASE3_L3_EXECUTION_PLAN.md)

| 优先级 | 方向 | 当前决策 | 可证实的价值与工作量 |
|---|---|---|---|
| 1 | Startup-constrained Layout | CONDITIONAL GO，申请离线代价评估 | 在满足启动节顺序与页门限下，评估跨前缀和残余边的局部性。先验证冻结输入可表达性，工作量低至中等。掌握目标变换与链接落地后再考虑原型。 |
| 2 | Native BP Identity | HOLD，优先收敛身份规范 | 防止 Root 将未观测的同名 TU 拉入启动集合。证据收集和判别工作量中等，新增诊断或修改 LLD 的成本另评。FFmpeg F0 仍需逐节成员证据。 |
| 3 | 多线程 Temporal Runtime | HOLD，独立研究 | 提升多线程 trace 的可解释性和重复性。语义、竞争、ARM32 性能、写出一致性、跨 DSO 与向后兼容均使成本较高。单线程继续支撑现有路径。 |

## 优先级 1 · Startup-constrained Layout

最小研究先使用已冻结的 199 个 O 节、158 个启动函数与 87 条有向边。硬约束是 O 内部顺序和可证实的 ISD、4/64 KiB 启动足迹不超过 E1。尝试把高权跨区端点靠近对应锚点，并比较 caller→callee 的中点和起点代理、关键 CABAC 边、图热点页以及 R–R 回退。先验证模型能复算四组。页模型使用实际 section size、alignment/padding、PT_LOAD 和页边界。新布局的 thunk 插入位置在链接前为推导或 UNKNOWN。

可进入独立原型评审的条件是固定启动门禁全部满足，对 E1 的图距离与跨区贡献有可复核的增益，关键 CABAC 边及 R–R 在预登记容差内。若冻结前缀已使主要目标不可改善，记录约束边界，再讨论放宽到受限启动窗口的单独实验。真实链接门禁还需证明节顺序、.text、range/interworking thunk、unwind、ABI 无超预算。优先验证外置名单是否能表达经批准的每 ISD 节序，无法表达时再评估最小 linker 接口。 [固定边](evidence/3.2b2b/fixed-87-edges.tsv) · [ARM32 约束](../phase1/WP1.2_CORRECTNESS.md#arm32-中插和-thunk)

## 优先级 2 · Native BP Identity

在 LLVM 22.1.8 中，Native BP 的 Root 规则会弱化完整符号区分，FFmpeg 的 `fill_decode_caches` CAVLC/CABAC 跨 TU 冲突已有精确对象证据。实际 post-ICF 代表资格、进入 BP 的成员和内部 rank 仍 UNKNOWN。Offline 准确命名与 Native 的真实候选选择分别待证。 [Root 规则](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/Common/Utils.cpp#L17-L22) · [BP 匹配规则](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/include/lld/Common/BPSectionOrdererBase.inc#L185-L214) · [跨 TU 回执](evidence/3.2b1r/root-collision.tsv)

最低成本验明 profile 身份 → 原始定义 → live post-GC/ICF 节的路径。设计先尝试完整符号加模块身份，promotion 需原 IR 和后端 provenance。只有在既定作用域唯一且映射有证据时才考虑 Root 回退。真正的 ICF 别名可汇入同一代表节。同 Root 的不同定义维持歧义。用两个内部同名 TU、同址 ICF 别名及 GC/promotion 定义变换前后的预期。验收需同次链接的候选、选中成员、每 ISD rank、未匹配原因和最终 Map/ELF，并满足名字与字节门禁。取得必要证据后才可单独申请 F0。BP Replay 还需证明名单可无外溢地表达同一成员与顺序，再申请 J0/J1。 [BP 重放限制](../phase1/BP_REPLAY_FEASIBILITY.md) · [Validator 证据契约](../phase2/validator/README.md)

## 优先级 3 · 多线程 Temporal Runtime

ARM32 证据显示函数的首次访问槽通过普通 64 位读写，DSO 内共享 32 位时钟非原子递增。可能有重复序号、覆盖与丢失。读取器在 timestamp 相同的情况下以 NameRef 排序。既有双线程 FFmpeg 两次 222 项、36 个位置变化，调度与数据竞争对差异的单独贡献仍 UNKNOWN。原子 profile counter 选项不覆盖此 runtime hook。 [Compiler-RT:21–27](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/compiler-rt/lib/profile/InstrProfiling.c#L21-L27) · [Profile 读取:483–498](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/llvm/lib/ProfileData/InstrProfReader.cpp#L483-L498) · [实测与 ARM 指令](IDENTITY_COMPATIBILITY_REPORT.md#多线程-timestamp-静态风险)

独立研究先界定观测语义，例如同一进程内首次触达的发布顺序，或每线程顺序和同步边界。最小对照分为 barrier 强制顺序、同函数并发竞争、独立槽并发、写出时线程退出/同步及 DSO 边界。以后可比较每槽单赢家与全局序号、每线程事件与离线合并，验收写出完整、无重号/覆盖、已知先后成立、同版读写兼容，并量化 ARM32 原子开销、profile 大小与插桩时间。对调度自由的 run 记录顺序波动和训练集合稳定性。优先用现有 runtime 反例建立可重现的判据，修改代码需另行审批。 [Runtime 功能基线](PHASE3_2A_TEMPORAL_RUNTIME_REPORT.md) · [真实 FFmpeg 数据](PHASE3_2B1_REPORT.md)
