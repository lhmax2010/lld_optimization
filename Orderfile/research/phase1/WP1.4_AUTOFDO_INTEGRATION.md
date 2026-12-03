# WP1.4 AutoFDO 与布局证据

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

运行期 IP 样本与离线 profile 之间，应保留独立可审计的转换记录。常见同源记录包括时间、IP、PID/TID、映射、Build ID、事件和周期。调用栈、分支轨迹、lost 记录、时钟域和启动阶段 marker 需要逐次核实。缺少时间、映射或生命周期证据时，首次观测和窗口范围保持 UNKNOWN。

- 采样可估计已观测的热函数、同一映射内的代码范围和跨 run 重复性。
- 聚合 AutoFDO profile 用于消费，既有样本先后、映射实例及未被采中的调用边无法从聚合计数恢复。
- CGProfile 是 SampleUse 后产生的编译期估计。原始动态调用次数、运行时局部性及端到端 Temporal IRPGO 分别需要对应实物。
- 统一检查架构、目标 ELF 身份、代码字节分母和阶段覆盖。ARMv7l Thumb-2 状态位归一化与 AArch64 的实际采集能力分开验证。

已归档的原生和 FFmpeg 分析支持静态布局实验。既有设备采样、产品数据和内部分支实现细节保留在受控档案。 [数据流](CGPROFILE_DATA_FLOW.md) · [PoC 设计](SAMPLING_ORDERFILE_POC_SPEC.md) · [Phase 3.1](../phase3/PHASE3_1_REPORT.md)
