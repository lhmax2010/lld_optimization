# Phase 3.2b-2a · FFmpeg ARMv7l Real Temporal Orderfile E0

**验收建议为 PASS_WITH_OPEN_ISSUES。** R-E0 的 199 个输入节按冻结名单顺序放置。158 个固定首帧前函数的 4 KiB 页覆盖由 **84 降至 39**，64 KiB 页覆盖由 **20 降至 4**。.text 减少 48 B，Thunk 不变。原 87 条调用边的加权距离按 Phase 3.1 口径增加 **41.93%**，最高权重 CABAC 边距离不变。建议 E1 **CONDITIONAL GO**，限待批准的残余 CDSort 对照。实机 A/B 保持 HOLD。 [完整对照](E0_LAYOUT_COMPARISON.tsv)

## G0 与配对

- 复用原 FFmpeg 8.0.1 ARMv7l Thumb-2/softfp AutoFDO Release。重新校验全部 367 个直接 ET_REL、库与脚本成员、版本脚本、AutoFDO profile 和链接工具。固定原 LLD 22.1.8、CPU 0、单线程、4 KiB max page size，以及关闭 ICF、GC Sections、RELR、CDSort 和 BP 的配置。三个 R-A1 归档链接的 ELF、Map、完整 argv、输入轨迹、依赖和诊断均按原 SHA256 复核。 [G0 回执](evidence/3.2b2a/g0.json) · [原 AutoFDO 输入](PHASE3_1_REPORT.md)
- 用同版 llvm-profdata 从 3.2b-1R 的固定 indexed Temporal profile 重放 canonical order，输出逐字节相同。保持原有 rank，仅去掉注释、四个 PoC marker 和四个已证实没有独立定义的条目。199 个保留符号在 Release 中各有唯一同名定义。完整 trace 的原分母为 199/203、首帧前为 158/162，已知字节覆盖分别为 98.38% 与 98.71%，通过原 90% 门槛。没有改写 Root、猜测别名或折叠歧义。 [冻结名单](evidence/3.2b2a/E0.order) · [首帧前集合](evidence/3.2b2a/startup-symbols.txt) · [上游身份校验](IDENTITY_COMPATIBILITY_REPORT.md)
- 两组实际 argv 的唯一差异是 R-E0 增加 `--symbol-ordering-file=<冻结文件>`。两组消费相同的对象、归档成员和库依赖。保持默认 symbol-order 告警，三次 R-E0 stderr 为空，ELF、Map、依赖和输入轨迹哈希各自相同。 [A1 argv](evidence/3.2b2a/R-A1/ld.argv.json) · [E0 argv](evidence/3.2b2a/R-E0/ld.argv.json) · [三次重复回执](evidence/3.2b2a/repeatability.json) · [LLD 精确名与告警路径](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/Writer.cpp#L1039-L1076)

R-A1 Build ID 为 `9d619e93c73f382f526b1ba153cdb5095dcd080a`，R-E0 为 `5b73431331406f7b14cec8daf4b94df9a0ac8257`。回退使用原 R-A1 或移除该单一链接参数。 [原始产物摘要](evidence/3.2b2a/size-unwind.json)

## 实际节序和启动页

Validator v0 对 R-E0 确认 199/199 唯一精确 ELF 定义，并对 Map 文本可直接按完整名关联的 123 个节测出 **0/7,503** 反序。其余 76 条的 Map 符号栏使用 demangled 显示。补充审计按冻结 ET_REL 的完整名、输入节、节内偏移和函数大小，与同名最终 ELF 地址及原 Map 行逐一绑定。199 个符号对应 199 个不同输入节。在由已消费脚本和默认 .text 规则推导的同一 ISD 中，固定 rank 的反序由 R-A1 的 **8,699/19,701** 降为 R-E0 的 **0/19,701**。R-E0 的这 199 个节位于非空、非合成 .text 输入节前缀。R-A1 的反序是对同一名单的反事实比较。 [Validator 与全量节序](evidence/3.2b2a/layout.json) · [逐符号 Map 行及 VA](evidence/3.2b2a/ranked-placement.tsv)

| 固定函数集合 | 字节区间并集 | 4 KiB VA / 文件页 | 64 KiB VA / 文件页 |
| --- | ---: | ---: | ---: |
| 首帧前 158 个 | 两组均 156,428 B | 84 / 84 → **39 / 39** | 20 / 20 → **4 / 4** |
| 完整名单 199 个 | 两组均 169,896 B | 89 / 89 → **43 / 43** | 21 / 21 → **4 / 4** |

首帧集合的 4 KiB 和 64 KiB 页分别减少 53.57% 和 80.00%。两个集合的代码区间完整落在文件背书的 executable PT_LOAD 中。首帧集合的 Release 字节约占 .text 的 4.64%。这些数据描述固定函数的静态位置，实际 RSS、缺页和启动耗时待设备验证。 [页与字节口径](evidence/3.2b2a/layout.json)

## 固定调用图与 CABAC

保留 Phase 3.1 的全部 87 条同域有效边及权重 1,306，端点按相同输入节绑定。旧报告的“中点”公式使用 caller 中心到 callee 起点。本轮保留该公式并附真实双中心值。E0 未应用调用图排序。 [逐边距离](evidence/3.2b2a/fixed-87-edges.tsv) · [图摘要](evidence/3.2b2a/fixed-graph.json)

| 指标 | R-A1 | R-E0 |
| --- | ---: | ---: |
| 加权起点距离 | 160,144.92 B | 222,727.21 B（+39.08%） |
| Phase 3.1 加权距离 | 150,991.75 B | 214,301.98 B（+41.93%） |
| 加权双中心距离 | 151,427.44 B | 216,211.82 B（+42.78%） |
| 相邻边 | 13 | 17 |

旧公式下 36 条缩短、7 条相同、44 条变长。原累计约 80% 权重端点的 4 KiB 页为 31 → 35，64 KiB 页均为 6。权重 324 的 `ff_h264_decode_mb_cabac → get_cabac_noinline` 仍相邻，起点距离 41,032 B，旧公式距离 20,516 B，双中心距离 20,612 B，两组相同。这与首帧页面聚拢同时发生，CABAC 整体运行代价仍为 UNKNOWN。 [CABAC 和端点证据](evidence/3.2b2a/fixed-graph.json)

## 体积、ABI、unwind 和构建成本

| 指标 | R-A1 | R-E0 |
| --- | ---: | ---: |
| .text / padding | 3,372,792 / 1,098 B | 3,372,744 / 1,050 B |
| Thunk 数 / 字节 | 22 / 264 B | 22 / 264 B |
| .ARM.exidx / .ARM.extab | 10,872 / 1,472 B | 10,880 / 1,472 B |
| ELF / 可执行 PT_LOAD | 23,422,660 / 3,377,328 B | 23,422,612 / 3,377,280 B |
| Link wall 中位数 / Peak RSS 最大 | 70.957 ms / 141,332 KiB | 97.709 ms / 133,788 KiB |

.text 的 48 B 降幅来自对齐 padding。22 个 thunk 均由实际指令和 PLT 目标确认是 Thumb 到 ARM 的状态转换，147 个调用站点，未见 range-only thunk。EHABI 索引增加一项，按同一输入节相对坐标比较的 4,564 份有效描述均一致。四个 PT_LOAD 权限和 4 KiB 对齐一致，完整 executable PT_LOAD 仍覆盖 826 个 4 KiB 页和 53 个 64 KiB 页。SONAME、145 个动态定义、288 个动态引用、版本、NEEDED、动态重定位类型计数、RELRO/NOW 和栈权限一致。原 .text 和 Thunk 无增长门禁通过。 [体积与归因](evidence/3.2b2a/size-unwind.json) · [ABI](evidence/3.2b2a/abi-summary.json) · [A1 PHDR](evidence/3.2b2a/R-A1/program-headers.txt) · [E0 PHDR](evidence/3.2b2a/R-E0/program-headers.txt)

E0 三次 wall 为 216.240、97.283、97.709 ms，均在原 30 秒和 1 GiB 峰值 RSS 预算内。A1 为此前在相同输入、工具与 CPU 配置下采集的归档值。本次非交错数据用于资源核对，组间 wall 差额的归因仍为 UNKNOWN。 [各次资源](evidence/3.2b2a/repeatability.json)

同一保留 ARM FFmpeg CLI 在 QEMU 中分别加载两组实际 DSO。两份公开 FATE 输入均无解码报错，输出 100 帧和 17 帧、176×144、yuv420p。保留 CLI 的 rawvideo 与 framehash 输出不可用，null sink 冒烟无法取得逐像素哈希，相应功能结论保持 UNKNOWN。 [A1 解码](evidence/3.2b2a/R-A1/qemu-smoke.json) · [E0 解码](evidence/3.2b2a/R-E0/qemu-smoke.json)

## 后续准入

**E1 CONDITIONAL GO。** 经另行批准后冻结同一 199 条名单和全部 Release 输入，以 R-E0 为配对基线，只开启 residual CDSort。分别检查名单前缀和固定首帧页是否保留、原 87 条边距离能否收敛，以及 CABAC、.text、Thunk、ABI 和重复性门禁。正式 A/B 及逐像素功能验收仍需后续证据。 [Phase 3 计划](../phase2/PHASE3_EXECUTION_PLAN.md)

**F0 HOLD。** `fill_decode_caches` 的 CAVLC 完整名与 CABAC 版分别对应不同 TU 的节，Root 去后缀后会合并候选。E0 使用完整精确名，只对名单中的 CAVLC 定义赋 rank。F0 的实际节代表及排序效果仍为 UNKNOWN。 [Root 冲突](evidence/3.2b1r/root-collision.tsv)
