# Standalone v1.0 实际执行记录

**冻结验收 PASS_WITH_OPEN_ISSUES。** 原始实验以 `c76b00bb094120355581401b819e56c7935333b1` 为基线。在 Ubuntu 24.04.5 x86_64 空目录使用上游 FFmpeg 8.0.1 和 LLVM 22.1.8 完成了一键流程。冻结整改使用留存 Profile、Release 闭包和原媒体，执行离线回归及受控重链接。原始数据和回执保持归档。 [原实验收据](evidence/RUN_RECEIPT.json) · [冻结回归](evidence/freeze/REGRESSION.json)

## 身份与功能

两段训练视频分别产生一条单 codec 线程进程的 Temporal trace，各含 212 项。LLVM BP 和 Google Clustering 都精确匹配 **205/212（96.70%）**。历史诊断中的 3 项缺 Training 独立符号，4 项缺 Release 独立符号。额外的正式核查用精确 IRPGO/TU、Release DWARF 的 inline origin 和调用者的 ET_REL/Map 共证明 7 项 Release inline-only，可独立排序的身份覆盖为 **205/205**。历史分类和原始分母保留；证明独立归档。 [原始身份 TSV](evidence/llvm-bp/identity.tsv) · [Inline-only 正式证明](evidence/freeze/INLINE_ONLY_PROOF.json)

原 Release ELF 与 baseline replay 字节一致。两种候选使用同一封存链接输入，205 个排名的实际地址顺序通过核对，动态符号和依赖签名相同。加载日志核对了 codec，确认 42 个训练帧和 30 个留出帧的候选 I420 输出与基线逐字节一致。这个 oracle 是对基线的差分，覆盖三段 MPEG-2 输入。Unwind 节大小已核对，完整 FDE 门禁仍开放。运行性能保留 `NOT_MEASURED`。 [原始量化 TSV](evidence/COMPARISON.tsv)

## 静态页数与地址敏感性

49→26（4 KiB）和 8→2（64 KiB）都是**原始链接实例**中 205 个已排名函数覆盖的虚拟页数。各组 .text 起点为 `0x33550`，函数代码地址范围并集为 102,829 B，理论下限为 26 个 4 KiB 页、2 个 64 KiB 页。

| 组别 | 原始 4 KiB 页 | 16 B 平移范围 | 原始 64 KiB 页 | 16 B 平移范围 | .text 字节 |
|---|---:|---:|---:|---:|---:|
| Baseline | 49 | 47–52 | 8 | 7–8 | 463,791 |
| LLVM BP | 26 | 26–27 | 2 | 2–3 | 463,839 |
| Google Clustering | 26 | 26–27 | 2 | 2–3 | 463,839 |

计算从实际 ELF 函数范围和 Map 开始，冻结回归重新链接的候选 ELF SHA 与原归档一致。按 16 B 步长在一个页周期内统一平移全部范围，保留函数相对位置。该模拟只描述页对齐敏感性。独立评审的另外两次实际链接体现在独立 ELF 收据中。`FFMPEG_CONFIGURATION` 将配置参数中的绝对工具路径存进 `.rodata`；实际观测到三个配置字符串分别长 1,315、1,447、1,387 B，.text 起始分别为 `0x33550`、`0x335d0`、`0x33590`，.text 大小相同。该页指标无法区分本次两个排序算法，也不衡量启动驻留页或性能。 [范围、分布与 SHA](evidence/freeze/PAGE_SENSITIVITY.json) · [路径样本](evidence/freeze/PATH_ALIGNMENT.tsv)

## 采集语义和确定性

- **固定 Profile 生成**。两种策略重新消费原归档 Profile 时，原生名单和 LLD 名单均字节一致。冻结验证以 Generation ID 区分发布，摘要带本次 ID 与实际 SHA。
- **同 workload 重新采集**。独立评审的 12 份可读原始 Profile 经离线复算。training-a 六轮有 3 种序列，第一处差异在第 191 项（零基下标 190），training-b 六轮只有 1 种序列。固定 training-b，将三种 training-a 序列分别输入生成器，BP 得到 1 种原生名单，Google 得到 3 种。观察只覆盖该批采集和该 workload。 [来源、各轮 SHA 与代表序列](evidence/freeze/REVIEW_STABILITY.json) · [离线复算脚本](review_stability.py)
- **跨环境复现**。CPU、编译和链接环境、绝对路径与 FFmpeg 其他线程的调度可能改变布局或观察顺序。原训练为单 codec 线程，CLI 仍有其他线程；输出 rawvideo 时，codec DSO 也可记录编码侧函数。Temporal 覆盖已插桩且在采集进程首次观测的函数，编译前置内联会影响探针边界，手写汇编和其他 DSO 未纳入本名单。v1.0 保持原两轮采集，跨环境 ELF 字节一致性未作为门禁。

## 冻结回归

使用原 Profile、原素材和原 sealed Release 的隔离输出目录测试。检查策略切换、同策略重新生成、错误请求策略、名单和 Profile 或 manifest 篡改、ABI/布局/ELF/Map 一致性，以及 LLD 成功产出后注入的布局失败。18 项冻结回归均通过。旧候选可留在磁盘作为历史结果，当前验证会拒绝；随后正常 relink 恢复。摘要绑定当前 strategy、Generation、link attempt 和实际文件 SHA。新增回执与原始实验目录分开。原始素材、Profile、ELF／Map 和功能证据已核查。 [原始资产核对](evidence/freeze/ORIGINAL_ASSETS.json) [冻结回归回执](evidence/freeze/REGRESSION.json) · [未关闭事项](FREEZE_OPEN_ISSUES.md) · [中文指南](USER_GUIDE.md)

有留存构建目录和独立评审采集目录时，可使用已冻工具离线重算。三条命令分别输出隔离回归、采集波动和内联证据。第三条需要 `pyelftools==0.32`。公开归档只保留收据、代表序列和必要的范围，原始二进制资产留在原目录。

~~~bash
scope=Orderfile/workflow/standalone
python3 -B "$scope/check_freeze.py" --original-work "$ORIGINAL_WORK" --out "$NEW_REGRESSION_DIR"
python3 -B "$scope/review_stability.py" --review-raw-root "$REVIEW_RAW_ROOT" \
  --profdata "$LLVM_ROOT/bin/llvm-profdata" --out "$REVIEW_RECEIPT"
python3 -B "$scope/check_inline.py" --original-work "$ORIGINAL_WORK" --out "$INLINE_RECEIPT"
~~~
