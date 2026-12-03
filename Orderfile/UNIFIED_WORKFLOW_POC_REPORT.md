# Unified Orderfile Workflow v0.1 PoC 报告

2026-12-03 · **PASS_WITH_OPEN_ISSUES。** 已完成 LLVM Temporal 和真实 Tizen Chromium-style 采集的双生成器闭环。四组新名单均生成并实际链接，八次重链接通过重复性检查，合计 **568 帧** I420 逐像素匹配。四组新实验的启动页均多于 E0/E1。保留已有 E0/E1/H1 为当前参考。产品启用保持 HOLD。 [机器生成对照](WORKFLOW_COMPARISON.tsv) · [复现](workflow/README.md)

## G0、采集与身份

- 冻结 FFmpeg 8.0.1 ARMv7l Thumb-2/softfp、LLVM/LLD 22.1.8、两段训练样本、真实 Temporal Profile、原 AutoFDO Release 闭包、生成器矩阵与放行条件。已有 A1/A2/E0/E1/H1 引用原产物证据，四个新组仅在 A1 的 CDSort OFF 命令追加实际名单。 [G0](workflow/evidence/g0.json) · [Release G0](workflow/evidence/release-g0.json)
- 采集重编 93 个 C TU，复用 17 个 ET_REL 与已有 launcher，独立编译一个 retained Tizen recorder。训练构建约 76 s。QEMU 中两场景各两次输出真实 raw dump，分别 201、185 条，重复语义完全一致。训练输出各与原 100、17 帧 I420 像素 oracle 一致，两个场景均报告 dropped=0。原 LLVM Temporal trace 长度为 200、185，来自同一冻结 profile，show 输出已重放。 [采集回执](workflow/evidence/capture.json) · [语义和计数](workflow/evidence/capture-semantics.json)
- 排除业务 marker 后，原 T/C 的 Release 唯一精确命中为 **199/203（98.03%）和 201/204（98.53%）**。本次两个 offset 场景无歧义/未映射 offset。仍有 4 个 T 和 3 个 C 的采集名字未通过 Release 匹配。共同投影为 **194 名**。实际四组的 194 个精确名均在开头 194 个独立输入节按名单顺序落地。 [身份清单](workflow/evidence/identity.json) · [生成器输入绑定](workflow/evidence/release-g0.json)

## 实际 Release 结果

| 组别 | 启动页 4/64 KiB（VA 和文件） | 87 边加权中点距离（B） | .text / padding（B） | Thunk / 字节 | ELF（B） |
|---|---:|---:|---:|---:|---:|
| T + LLVM Offline BP | 42/6 | 215,642.60 | 3,372,712 / 1,018 | 22 / 264 | 23,422,580 |
| T + Chromium Clustering | 42/6 | 220,751.82 | 3,372,776 / 1,082 | 22 / 264 | 23,422,516 |
| C + LLVM Offline BP | 43/6 | 215,653.48 | 3,372,712 / 1,018 | 22 / 264 | 23,422,580 |
| C + Chromium Clustering | 42/6 | 220,752.56 | 3,372,776 / 1,082 | 22 / 264 | 23,422,516 |
| 既有 E0 / E1 / H1 | 39/4 | 214,301.98 / 39,035.61 / 34,894.88 | 见 TSV | 22 / 264 | 见 TSV |

各新组的 linker trace 和依赖集合核对通过，输出 ELF、Map 及日志相应哈希组内一致。ABI、Unwind 以及原 4,564 个输入节有效 EHABI 描述通过。均为 22 个 interworking thunk，无新增 range-only thunk。CABAC 最高权重原始边的中点距离四组均为 20,516 B，节间距为 0。Validator v0 报告各组精确匹配 194/194。Validator 未从普通 Map 建立每项 ISD，effective 为 UNKNOWN。实际节序由独立 ET_REL 输入定义、Map 与最终 ELF 联合核对。 [逐组实际审计](workflow/evidence/release-results.json) · [逐像素 oracle](workflow/evidence/oracle-frames.tsv)

## 决策与限制

- **接入 Workflow CLI。** 同 trace 交叉对照可重现，保留已有 CDSort 和 H1 路径。生产比较继续以冻结 E0/E1/H1 为参考。新组使用共同投影和 CDSort OFF，暂不替换生产名单。 [算法归因](GOOGLE_ORDERFILE_COMPARISON.md)
- **待验证。** Android 原生 runtime、真实 Chromium 产品 dump、跨进程和多线程、产品阶段对齐、环境与实际性能保持 UNKNOWN。新组整体启动页回退约 3–4 个 4 KiB 页、2 个 64 KiB 页。暂无授权的实机收益数据。H2、F0、BP Replay 和正式实机 A/B 继续 HOLD。 [验证回执](workflow/evidence/test-results.json) · [项目实机计划](research/phase3/PHASE3_L3_EXECUTION_PLAN.md)
