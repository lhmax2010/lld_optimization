# Generic Orderfile Core v1.1 Phase 1 最终定点整改

固定复审基线为 `554a0fab8d090d58075af149f6a34a4d6a2c849f`。P1-1、P1-2、P1-4 沿用定向复审的 CLOSED 结论。P1-3 的剩余回执问题已按独立复现路径修复并通过开发侧回归，等待最终独立确认。Phase 2 保持 HOLD。

## Generation 发布门禁

`generate` 持工作目录锁，将 `active.json` 原子更新为 `STARTED`，使上次 Generation 失效。临时目录完成全部生成和依赖检查，计算完整回执与依赖锁的 SHA256，发布 Generation 目录，再原子写入含 Generation ID 和两个 SHA256 的 `PUBLISHED` 记录。正常报错登记为 `FAILED`。如果进程在目录发布后退出，Guard 仍看到 `STARTED`，且两个入口均拒绝消费。旧记录格式需按原受管输入重新生成。

`replay` 和 `verify` 在读取 Manifest 或调用工具前，确认状态和回执原始字节 SHA256，再检查 Generation ID、依赖锁和既有产物证据。复审负例将生成器 ID 或采集场景单独改动，两种入口均拒绝，原发布记录和链接回执保持原值。额外测试其他字段、仅改变回执字节、ID 和依赖锁不符、失败状态、旧格式、目录换入后立即退出以及恢复有效回执。固定输入合法重生成后仍需重新重放，旧 Replay 会被拒绝。 [38 项定点检查](evidence/final-review/GENERATION_PUBLICATION_TESTS.json)

## 真实 Training-inline 样本

样本的 east TU 按定向复审原件逐字节恢复。west TU 与功能驱动复用既有原创代码，并与复审原件核对字节。训练使用 LLVM 22.1.8 Temporal 插桩和 `-mllvm -disable-preinline`，使真实 trace 记录 `transform`，之后编译将其内联。Release 用同一源文件通过条件宏保留该函数的一个独立定义，以隔离所验证的身份机制。本轮重新构建并采集该小型样本的两份真实 profraw，回执分别记录复审原件和本次运行的 SHA256。

BP 和 Google 均以 5 项直接绑定加 1 项 `TRAINING_INLINE_TO_RELEASE_OUTLINE_VERIFIED` 达到 6/6，实链验证各放置 6 项。两组基线和候选均通过三个功能输入，输出 `19`、`36`、`46 34`。五项负例覆盖错误 TU、inline origin、inline 范围、caller 范围和歧义 Release 定义。 [样本源码](examples/training_inline_east.c) · [可复现入口](test_training_inline.py) · [实际证据](evidence/final-review/TRAINING_INLINE_SAMPLE.json)

~~~bash
python3 -B Orderfile/workflow/generic/test_training_inline.py --llvm-dir "$LLVM_ROOT" --out "$TRAINING_INLINE_OUT"
python3 -B Orderfile/workflow/generic/test_publication.py --manifest "$DEMO/google.json" --out "$PUBLICATION_OUT"
~~~

样本需 `pyelftools==0.32`。定点发布测试使用已完成的双 TU 示例目录 `$DEMO`。本轮标靶故障只在隔离目录实现。

## 真实回归和冻结资产

原 15 项、新增 23 项、定点 38 项及样本 5 项负向检查均通过。普通双 TU 和改名配置各通过 6/6 匹配、实际 LLD 排序及三项功能测试。v0.1、v0.2、v0.3 及 Standalone v1.0 冻结回归通过。

FFmpeg 使用冻结 Build ID、真实 Profile 和 Release 闭包重新生成并重放。两种策略的 native 和 Release 名单均与已有历史证据字节一致。保留 205/212 原始匹配、7 个证实的 inline-only 排除、205/205 可排序项、151,195/152,189 B 已知训练字节覆盖。两种策略均放置 205 项，各通过 72 帧 I420 差分。运行性能继续为 `NOT_MEASURED`。 [回归汇总](evidence/final-review/REGRESSION_SUMMARY.json) · [FFmpeg 冻结对照](evidence/final-review/FFMPEG_PUBLICATION_REGRESSION.json)

## 后续 P2

- 为 Google 单点 Trace 缺完整集合提供具体的阻断诊断。
- 在生成前预检多符号共用输入节引发的排序碰撞。
- 记录编译宏与生成头文件来源。
- 明确动态 ABI、Unwind 和外部功能 Oracle 的证据边界。
- 转换 Meson/Ninja 的 TU 证据。

等待 P1-3 最终独立确认后再决定冻结准入。
