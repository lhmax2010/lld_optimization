# Phase 3.2b-2b · FFmpeg ARMv7l Temporal Orderfile + CDSort

**验收建议为 PASS_WITH_OPEN_ISSUES。** E1 完整保留 E0 的显式节序及固定首帧页覆盖。87 条调用边的加权距离较 E0 下降 **81.78%**，仍比纯 CDSort 的 A2 高 **15.55%**。四组的 568 帧 I420 逐帧 SHA256 均通过。E1 可作为后续实机对照候选，实机 A/B 和 F0 继续 HOLD。 [四组对照 TSV](E1_LAYOUT_COMPARISON.tsv) · [残余排序分析](RESIDUAL_CDSORT_ANALYSIS.md)

## G0 与可复现链接

- 校验 FFmpeg 8.0.1 ARMv7l Thumb-2/softfp 的原 AutoFDO Release 锁、367 个直接 ET_REL、归档成员与依赖、版本脚本及原 LLD 22.1.8。E0 的 199 条完整名、158 个固定首帧前函数、原 indexed Temporal profile 和两个 90% 门槛均按原摘要核对。 [G0](evidence/3.2b2b/g0.json) · [原 E0 名单](evidence/3.2b2a/E0.order)
- R-E1 与 R-E0 实际命令只有 `--call-graph-profile-sort=none` 改为 `cdsort`。BP startup/compression、ICF、GC、RELR 均关闭，单线程及 4 KiB max-page-size 固定。E1 三次 ELF、Map、诊断和输入依赖哈希相同。三个历史组各复核原三次 argv 和产物哈希。保留默认 symbol-order 诊断，E1 三次 stderr 为空。 [E0 argv](evidence/3.2b2b/R-E0/ld.argv.json) · [E1 argv](evidence/3.2b2b/R-E1/ld.argv.json) · [重复性](evidence/3.2b2b/repeatability.json)

## 真实布局及固定启动页

| 指标 | R-A1 | R-A2 | R-E0 | R-E1 |
| --- | ---: | ---: | ---: | ---: |
| 同一默认 ISD 的名单反序 / 可比对数 | 8,699 / 19,701 | 9,177 / 19,701 | 0 / 19,701 | **0 / 19,701** |
| 连续显式输入节前缀 | 0 | 0 | 199 | **199** |
| 固定 158 个首帧前函数 4 KiB VA / 文件页 | 84 / 84 | 90 / 90 | 39 / 39 | **39 / 39** |
| 同一函数集 64 KiB VA / 文件页 | 20 / 20 | 20 / 21 | 4 / 4 | **4 / 4** |
| 固定首帧前函数代码字节并集 | 156,428 | 156,428 | 156,428 | **156,428** |
| 87 条边加权距离，Phase 3.1 口径（B） | 150,991.75 | 33,781.35 | 214,301.98 | **39,035.61** |
| 同一图的加权双中心距离（B） | 151,427.44 | 35,354.01 | 216,211.82 | **40,643.56** |

Validator v0 在 E1 核实 199 个唯一精确名和已绑定的名单参数。其 Map 同名栏可直接关联的 123 个节有 0/7,503 反序。对另 76 条，补充审计以精确 ET_REL 符号、输入节、节内偏移和大小验证最终 ELF/Map，合计 199 个独立节。E0 和 E1 前缀的节次序及相对偏移相同。在已消费脚本和默认 .text 规则下，A1/A2 的反序为反事实比较。页统计取固定函数区间在 PT_LOAD 上的并集，A2 的 64 KiB 文件页与 VA 页分别统计。 [Validator 和实际页覆盖](evidence/3.2b2b/layout.json) · [逐节地址](evidence/3.2b2b/ranked-placement.tsv)

Phase 3.1 距离沿用 caller 输入节中心到 callee 起点。E1 相对 E0 的改善来自跨前缀边和残余内部边，显式名单内部的 48 条边距离不变。相对 A2，E1 的首帧页更紧凑，整体调用距离仍较长。 [87 条逐边证据](evidence/3.2b2b/fixed-87-edges.tsv) · [分组贡献](evidence/3.2b2b/edge-class-contributions.tsv)

## CABAC、体积和 ABI

最高权重 CABAC 边 `ff_h264_decode_mb_cabac → get_cabac_noinline` 权重 324，两个节均在残余区。E1 相对 E0 的起点距离由 41,032 降至 11,528 B，但 callee 移到 caller 之前，双中心距离由 20,612 增至 31,948 B，节间距由 0 增至 11,336 B。相对 A2，双中心距离从 63,140 降至 31,948 B。CABAC 实际 CPU 代价仍为 UNKNOWN。 [CABAC 地址与距离](evidence/3.2b2b/fixed-graph.json)

| 指标 | R-A1 | R-A2 | R-E0 | R-E1 |
| --- | ---: | ---: | ---: | ---: |
| .text（B） | 3,372,792 | 3,372,792 | 3,372,744 | **3,372,728** |
| .text padding（B） | 1,098 | 1,098 | 1,050 | **1,034** |
| Thunk 数 / 字节 | 22 / 264 | 22 / 264 | 22 / 264 | **22 / 264** |
| .ARM.exidx（B） | 10,872 | 10,968 | 10,880 | **10,944** |
| 完整 ELF（B） | 23,422,660 | 23,422,724 | 23,422,612 | **23,422,660** |
| 链接 wall 中位数（ms） | 70.957 | 72.966 | 97.709 | **74.438** |
| Peak RSS 最大（KiB） | 141,332 | 141,640 | 133,788 | **135,076** |

E1 相对 E0 减少 16 B 的 .text 对齐 padding。22 个 thunk 均为已有的 Thumb 到 ARM PLT 状态转换，147 个原分支站点一致，未见 range-only thunk。E1 的 .ARM.exidx 增加 8 条，四组按输入节相对坐标核对的 4,564 个有效 unwind 描述一致，.ARM.extab 各为 1,472 B。SONAME、导出与引用、符号版本、依赖、动态重定位类型计数及 PT_LOAD 权限和对齐一致。E1 三次均在原资源预算内。历史和当前 wall 来自不同采集批次，差值只作成本记录。 [体积与 unwind](evidence/3.2b2b/size-unwind.json) · [ABI](evidence/3.2b2b/abi-summary.json) · [E1 PT_LOAD](evidence/3.2b2b/R-E1/program-headers.txt)

## 四组逐像素 oracle

复用 `decode_poc` 的 Annex B 送包、单线程解码和 I420 紧凑输出，只构建一份公共测试 launcher。删除训练 marker 引用以绑定 Release DSO，并增加显式输入尺寸与流重排延迟。独立 CABAC H1 的初次 API 探针只输出 23 帧，匹配已知 oracle 的第 1、4–25 帧。按同一输入的 ffprobe 探测，将 `video_delay=2` 通过 `avcodec_parameters_to_context` 在 open 前传入，复现 25 帧的显示顺序。两份训练样本继续使用原 100、17 帧 oracle。 [launcher 与 H1 设置](evidence/3.2b2b/oracle/cabac-harness-setup.json) · [复验源码](evidence/3.2b2b/oracle/decode_release.c)

每组均在 QEMU 确认实际装载对应 Build ID 的 `libavcodec.so.62`，并使用同一 Release `libavutil`。三个样本、每组 142 帧的 I420 全流和逐显示帧 SHA256 均通过，共 **568/568**。H1 只用于独立功能验证。 [产物身份和全流哈希](evidence/3.2b2b/oracle/oracle-results.json) · [逐帧对照](evidence/3.2b2b/oracle/oracle-frames.tsv) · [实际装载](evidence/3.2b2b/oracle/loader-opens.json)

## 下一步决策

E1 通过本阶段的链接可复现性、显式节序、启动页、.text/Thunk、ABI 和逐像素功能门禁。保留 E1 为实机候选，A2 是后续最直接的对照，因为两组共享 CDSort，仅 E1 启用既定名单。设备和 PMU 门禁解除并获得授权后，再用首帧时间和 CABAC cycles/frame 判断静态启动页收益能否覆盖调用布局代价。正式 FFmpeg A/B 继续 HOLD。F0 的 CABAC/CAVLC 跨 TU Root 冲突独立保留。 [F0 冲突证据](evidence/3.2b1r/root-collision.tsv)
