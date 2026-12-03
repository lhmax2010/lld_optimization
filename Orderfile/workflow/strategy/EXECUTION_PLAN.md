# v0.2 实验边界与执行计划

基线为 v0.1 冻结整改 `5af22b458cdbcea815fe6a5f0c04ad6910fa8ff3`。主机阶段冻结 FFmpeg 8.0.1 commit、LLVM/LLD 22.1.8、Compiler-RT、真 AUD/SVA 原始 Profile、413 个 Release 闭包文件、4,564 个节、158 个启动函数和 87 条调用边（总权重 1,306）。保留 ICF/GC/BP/RELR 原开关。每个新候选仅调整 Orderfile 与指定 CDSort 开关，两遍确定性链接共十次。保留完整受控 argv，公开参数差异和哈希。 [G0 回执](evidence/EXTENDED_POC_G0.json) · [参数差异](evidence/argv-delta.json) · [固定政策](policy.json)

两份原始 trace 等权、独立输入。生成后冻结候选名单及静态评分规则，再运行 CABAC Holdout，通过共同的留出函数集合评价各组。默认筛选要求 VA 与文件口径启动页不超过 E1 的 39/4，再按固定边距离排名。尺寸和 Thunk 相对 A1 无增长。 [候选冻结](evidence/candidate-freeze.json)

设备阶段固定单线程、CPU 3 和可执行隔离目录。先 pilot，再测训练两场景和 CABAC 冷暖启动，长视频稳态单列。I420 文件校验与计时分开，首帧和末帧 smaps 单列。每轮保留温度、频率、负载及文件缓存证据。达到 75 °C 停止，解码失败、库身份不符及无效内存样本保留异常行。 [设备方案](DEVICE_REPLAY.md) · [原 L3 计划](../../research/phase3/PHASE3_L3_EXECUTION_PLAN.md)
