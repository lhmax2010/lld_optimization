# Generation v0.3 · 真实资产准入与 P0 整改

**准备实现 PASS_WITH_OPEN_ISSUES · 真实资产 PARTIAL_PASS · 实际生成 0/15 · 正式联合实验 HOLD。**

Generation 基线为 `88b9981575f0ac1a28301295c30bac574d59ed00`，AutoFDO 共享提交为 `f58bb869a6024fca5d92a901462e51fe119f8e5c`。重新通过 175 个共享文件哈希核验。C_E 10 轮 8,770 条、C_A 10 轮 8,720 条与 JSONL 逐条一致。进程引用、原始 Git 成员及 SHA、七个 provider 和单位权重保持分开。固定 parser 检查 dropped/unresolved，20 轮 late 均为零。70 份 C_U profraw 绑定十轮、记录 PID、原文件和 provider；三库相同的真实 trace 与合并文件字节重放通过。训练使用 BBB 720p 冷态 60 帧，正式评价仍采用 M6 预登记场景。 [核验回执](REAL_REMEDIATION.json) · [共享来源](https://github.com/lhmax2010/autofdo_bolt_agent/tree/f58bb869a6024fca5d92a901462e51fe119f8e5c/docs/shared/orderfile_joint)

| Review 项 | 整改及当前证据 |
| --- | --- |
| F-01 | 实现并实测训练侧 `VERIFIED_DEBUG_ELF_DWARF_TU`，C_A 和 C_E 共 1,236 个观察身份通过。Release 仍使用 ET_REL + Map + ELF + TU。 |
| F-02 | 实现引用回执、独立 Build ID、段／节／ABI／Unwind 等价复核。固定共享资产及本轮复核的 AutoFDO 远端共享目录暂无 A-DEF 三库参考 ELF/Map 与等价回执。三个现有 A-DEF 部署 ELF、封存 ET_REL 和 response 均已审计。Release Admission BLOCKED。 |
| F-03 | 实现 Map 绑定的 `validator-inline-only-v1`。C_E 15 个、C_U 45 个逐项找到同名、同 TU 的内联候选。缺 Reference Map，正式证明数为 0。 |
| F-04/F-06/F-07 | REAL 从固定 Git SHA 读取原 TSV/profraw。JSONL 只用于已归档的真实逐条复核与合成夹具。运行时拒绝来源覆盖、缺失或重复轮次、额外或未声明的 provider 和非零 Entry 完整性标记。独立轮次可保留相同 SHA。 |
| F-05 | Google 和 LLVM BP 消费相同的已验证训练身份序列。生成后才投影，保留 native/release 顺序及排除原因。J1/J2 可消费同一训练语料和投影接口；J8 继续由 AutoFDO 按联合预登记定义执行。未收到 AutoFDO 的 J1/J2/J8 对接回执。 |
| F-09 | C_U 的 256 个带前缀 IRPGO 身份逐个绑定到实际 CU/TU。先使用真实 profraw 做原生 merge/order，再投影到 A-DEF。C_U 原 Map 和与独立 Release 定义相关的两项训练内联证据仍缺。 |

## 待交付并独立复核

1. AutoFDO 侧提供 A-DEF 三库使用原 ET_REL、原 response 和原 LLD 的无排序参考链接输出。每库交付已哈希的 reference ELF、匹配 debug ELF、LLD Map、reference link receipt、RPM 部署 ELF 锁及 deployment-equivalence 回执。Generation 侧不自行参考重链接。
2. AutoFDO 侧交付 C_U 原 Map 或按联合评审认可的可验证等价证据。现存 C_U、A-DEF 部署 Build ID 继续分别记录，引用 reference ELF 的 Build ID 独立校验。
3. 收到闭包后依次尝试 J4/J6、J3/J5、J7。每臂只有通过三库身份及证据门禁后才写名单。为 J1/J2/J8 确认相同的后投影契约与各臂 CDSort 定义，再进入双方共同 G0。

两次真实只读诊断的公开结果字节一致。9 项新增证据测试、7 项联合生成回归和 v0.1/v0.2 冻结证据检查通过。新增回归均为合成夹具。无新采集、FFmpeg 编译、正式参考重链接或板测。 [G0 草案](JOINT_G0_DRAFT.json) · [名单交付清单](J3_J7_ORDERFILE_DELIVERY.tsv)
