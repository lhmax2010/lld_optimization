# Phase 3.3c · H1 Real Link Validation

2026-12-03 · **验收建议 PASS_WITH_OPEN_ISSUES。** R-H1 通过 G0、三次确定性重链接、冻结的布局门禁、CRT/ABI/unwind 静态检查和 ARM QEMU 功能验证。实际 4,564 个输入节的顺序和 VA 全部命中离线模型。启动足迹仍为 **39 个 4 KiB 页、4 个 64 KiB 页**，加权中点距离相对 R-E1 的跨区、全图及 R–R 降幅分别为 **11.93%、10.61%、14.38%**。物理设备上的这些布局变化对应的运行收益仍为 UNKNOWN。 [实际对照 TSV](H1_REAL_LINK_COMPARISON.tsv) · [模型误差](MODEL_PREDICTION_ERROR.md)

## G0 与唯一实验变量

原 199 条顺序保持逐字节一致，追加 Phase 3.3b 冻结的 32 个完整名，共 231 条。核对 413 项原 G0 输入、三份 R-E1 链接记录、ABI 及工具版本锁。源对象、已提取 archive 成员、脚本、LLD 22.1.8、CDSort 和其他参数沿用 R-E1，最终 438 个 LLD 参数只更换实际 Orderfile，差异在第 438 项。链接 trace 一致，依赖差异只有名单路径。三次 ELF、Map、依赖文件、trace 和 stderr 哈希分别一致，三个 stderr 都为空。三次链接约 192/77/91 ms，峰值 134,888 KiB。单组结果保留原始资源收据。 [G0](evidence/3.3c/g0.json) · [231 条名单](evidence/3.3c/H1.order) · [公开版 argv](evidence/3.3c/ld.argv.json) · [重复性](evidence/3.3c/repeatability.json)

R-H1 Build ID 为 `49113a3b4d8bcc65c20bf287ccdbb26e6b924d52`，ELF SHA256 为 `7ef1ee412dbaf448d2a4aba2d3ff2903bc69635e52c82cf86e02d9bb1b301078`。全部 231 个精确名分别绑定实际输入节。第 230、231 个输入节分别由大小为零的 `call_weak_fn` 和 `deregister_tm_clones` 符号命中。 [ELF/Map 证据](evidence/3.3c/static.json) · [逐节地址与实测 rank](evidence/3.3c/placement.tsv)

## 冻结门禁与静态结果

| 项 | R-E1 | R-H1 | 结果 |
|---|---:|---:|---|
| 199 节前缀 | 固定 | 顺序、每节 VA 相同 | PASS |
| 固定 158 个启动函数 4/64 KiB 页，VA 与文件 | 39/4 | 39/4 | PASS |
| 固定 hot80 端点 4/64 KiB 页，VA 与文件 | 28/3 | 28/3 | PASS |
| 87 边加权中点距离（B） | 39,035.61 | 34,894.88 | −10.61%，门限 −3% |
| 28 条跨区边加权中点距离（B） | 109,347.71 | 96,303.84 | −11.93%，门限 −10% |
| R–R 加权中点距离（B） | 30,015.02 | 25,697.51 | −14.38%，三口径均过非劣门禁 |
| CABAC 关键边起点 / caller 中心 / 双中心 / gap（B） | 11,528 / 32,044 / 31,948 / 11,336 | 5,132 / 25,648 / 25,552 / 4,940 | 四项均少 6,396 B |
| .text / padding（B） | 3,372,728 / 1,034 | 3,372,728 / 1,034 | PASS |
| interworking thunk 条数 / 字节 / 调用点 | 22 / 264 / 147 | 22 / 264 / 147 | 实际 Thumb reloc 与 PLT 目标对应，range-only 为 0 |
| .ARM.exidx 条数 / 字节 | 1,368 / 10,944 | 1,370 / 10,960 | 按节归一化后 4,564 节 unwind 描述完全一致 |
| executable PT_LOAD 文件字节 / ELF 字节 | 3,377,264 / 23,422,660 | 3,377,264 / 23,422,660 | ABI、导出/引用、依赖/版本、动态重定位类型与段权限检查通过 |

O–O 的 48 条边在三种距离口径均保持。R–R 的起点/中点/双中心距离变化为 −20.42% / −14.38% / −14.22%。全图及跨区的起点、双中心也通过非增长门禁。比较使用同一 87 条有向边和总权重 1,306。 [全指标和判据](H1_REAL_LINK_COMPARISON.tsv) · [EHABI、Thunk 和符号校验](evidence/3.3c/static.json)

### 单独报告三条 R→O 退化边

| caller → callee | 权重 | caller 中心到 callee 起点，E1 → H1（B） | 增量（B） |
|---|---:|---:|---:|
| ff_h264_decode_mb_cabac → ff_h264_check_intra4x4_pred_mode | 23 | 98,748 → 132,716 | +33,968 |
| ff_h264_decode_mb_cabac → ff_h264_check_intra_pred_mode | 14 | 98,364 → 132,332 | +33,968 |
| bsf_list_flush → av_packet_unref | 1 | 138,820 → 141,480 | +2,660 |

三条边的起点与双中心结果也分别增加 33,968 / 33,968 / 2,660 B。R→O 类内加权中点均值增加 **33.26%**，权重合计 38。该类退化在 Phase 3.3b 已披露，冻结门禁对跨区合计、R–R 和权重 324 的 CABAC 关键边判定。H1 保留这三条边作未来实机诊断项。 [三个配对的全部口径](H1_REAL_LINK_COMPARISON.tsv) · [3.3b 冻结结果](STARTUP_CONSTRAINED_LAYOUT_REPORT.md)

## CRT 与 QEMU 功能

- R-H1 的 `call_weak_fn` 和 `deregister_tm_clones` 实际落在 0xc0fdc 和 0xc1000，分别保持 ARM 和 Thumb 状态，符号大小均为零。重定位后的 `_init` 直接调用前者，`__do_global_dtors_aux` 直接调用后者，`frame_dummy` 仍跳转至 `register_tm_clones`。DT_INIT/DT_FINI 和两项 init/fini array 指向相应 CRT 符号，数组各 4 B，均具 R_ARM_RELATIVE。 [静态 CRT 证据](evidence/3.3c/static.json)
- 在同一 ARM user-mode 环境，使用同一个最小 DSO 生命周期探针检查 E1 与 H1。每组两次显式 dlopen/dlclose，解码器符号归属及 API 调用通过，dlclose 后目标从 loader link map 消失。第三次打开留到进程退出。guest loader 各记录三次 init、三次 fini 和两个 link map 销毁事件。探针单独编译，仅链接测试可执行文件。 [生命周期回执](evidence/3.3c/lifecycle.json) · [探针源码](h1_real/lifecycle_probe.c)
- 复用既有 ARM 解码器 launcher 和输入，H1 逐帧匹配 **100 + 17 + 25 = 142 帧** I420，CABAC 保留原 video_delay=2。实际加载 H1 的 Build ID/SHA 与冻结产物一致。加载的 libavutil 哈希也与原对照一致。 [逐帧数据](evidence/3.3c/oracle-frames.tsv) · [QEMU 回执](evidence/3.3c/qemu-oracle.json)

## 下一步决策

**R-H1 通过真实链接准入，可保留为后续独立批准的功能和性能候选。** 继续保留 E1 作为主要参照和回退点。若 PMU 恢复并获得实机授权，可单独登记 E1/H1 配对与三条 R→O 诊断门禁。当前冻结的 FFmpeg 实机 A/B 仍为 **HOLD**，H2、F0 和 BP Replay 同样 HOLD。 [实机准入计划](PHASE3_L3_EXECUTION_PLAN.md) · [复现步骤](evidence/3.3c/REPLAY.md)
