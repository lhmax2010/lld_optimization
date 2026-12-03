# 固定 M6 资产审查

AutoFDO 固定提交为 `3f9962d160f1614958d5330a1aa7382d289ccc25`。Orderfile 基线为 `0aa1b7eb34a3f7ee8b0a67af938eaa7482ab829f`。索引记录了八项指定资产及解析器依赖的 Git blob 和 SHA256。复用代码从固定 Git 对象只读载入，公开归档保留路径、哈希及分析。 [资产索引](SHARED_ASSET_INDEX.json)

## Entry 记录与地址

| 证据 | 结论 |
|---|---|
| Runtime 19–67 | 每进程一张全局表，容量 (2^{17}) 个唯一返回位置。ARM 清除 Thumb bit。原子 CAS 去重，原子槽序产生过程内观测顺序。并发序的口径为槽提交顺序，Runtime 无时间戳、线程 ID 或真实调用次数。表满探测失败累加 dropped。 |
| Runtime 111–161、180–182 | `atexit` 关闭 admission 并等待已进入的记录完成，通过执行型 PT_LOAD 和 GNU Build ID 识别 provider。落盘记录为序号、Build ID、ELF-relative return PC、load bias，footer 记录 unresolved 和 late 快照。退出前卸载的 DSO、异常退出、未生成完整 footer 等需要据实判断。源码中无 fork 边界标记、线程标记或首帧 marker。场景、进程及阶段须由外部控制清单绑定。 |
| Parser 86–113 | v1/v2 均验证头尾、序号、记录数和零 dropped/unresolved。v2 增加 load bias 和 late。v1 缺失项保留 `NOT_RECORDED`。late 表示封口后观察到的回调，不能加回已冻结的序列。 |
| Symbolizer 120–152、file mapping 320–334 | `return_pc_elf` 为返回地址减 load bias。ARM 上清 Thumb 位后减 1 得调用指令范围中的**最后一字节探针**。这不是已解码的 BL/BLX 首地址。文件偏移从可执行、文件支持的 PT_LOAD 推得 `p_offset + probe − p_vaddr`。函数入口来自覆盖该 probe 的正大小符号 `st_value`（ARM 清 bit），三者分别保存。原 symbolizer 选最近的覆盖区间，adapter 复用原解析器及 PT_LOAD 映射并保留所有重叠区间。 |

[M6 Entry Runtime](https://github.com/lhmax2010/autofdo_bolt_agent/blob/3f9962d160f1614958d5330a1aa7382d289ccc25/workflow/packages/ffmpeg/build/m6_entry_runtime.c#L19-L183) · [解析与地址映射](https://github.com/lhmax2010/autofdo_bolt_agent/blob/3f9962d160f1614958d5330a1aa7382d289ccc25/workflow/afdo_wf/launch_layout.py#L40-L152)

## 生成、构建身份与分工

- `launch-layout.patch:25–70,100–112` 将 Entry 与 Temporal 作为不同构建选项，Entry 使用 `-finstrument-function-entry-bare` 和一个共享 recorder。补丁为三库分配独立 Orderfile 路径，保留链接捕获；其中 BP 的 `--irpgo-profile` 是 AutoFDO 侧负责的另一种链接方式。源码默认配置不能证明实际 CDSort。 [构建补丁](https://github.com/lhmax2010/autofdo_bolt_agent/blob/3f9962d160f1614958d5330a1aa7382d289ccc25/workflow/packages/ffmpeg/build/launch-layout.patch#L25-L112)
- Median Rank 对每个独立 run 记录名次，取该函数已出现名次的中位数，以 ELF 地址和名字平局排序。M6 OF-C 每进程、每 DSO 去重并调用 Chromium，`size_map=None`。M6 历史控制器会展开 aliases，v0.3 先做身份等价和歧义审查，以同一已验证投影输入比较 Google/BP。旧 OFH 的阈值、热函数移除和统计接口继续归 AutoFDO。 [Median Rank](https://github.com/lhmax2010/autofdo_bolt_agent/blob/3f9962d160f1614958d5330a1aa7382d289ccc25/docs/workflow/m6/evidence/l2-20261202/process-sources.py#L175-L184) · [OF-C/OFH](https://github.com/lhmax2010/autofdo_bolt_agent/blob/3f9962d160f1614958d5330a1aa7382d289ccc25/docs/workflow/m6/evidence/l3-poc-20261203/controller/orders.py#L9-L65)
- M6 vendored `chromium_cluster.py:207–219` 增加了同大小簇的符号元组平局键，原上游版本只有簇大小键。v0.3 固定 Orderfile 已验证的原上游文件，保持 `size_map=None`，在独立解释器重复生成。平局导致重放不同则封锁该名单。正式 G0 需锁定这项生成器语义。 [M6 vendored 差异](https://github.com/lhmax2010/autofdo_bolt_agent/blob/3f9962d160f1614958d5330a1aa7382d289ccc25/docs/workflow/m6/evidence/l3-poc-20261203/controller/chromium_cluster.py#L195-L223) · [原版哈希](SHARED_ASSET_INDEX.json)
- `layout_relink.py:112–150` 验证 LLD、闭包及编译 Profile 后回放 argv，Orderfile 与 Native link-time BP 互斥，只有显式请求才加入 CDSort OFF。`layout_link_provenance.py:74–99` 把 collector-only 例外绑定到已核验 archive 和实际提取的 member。推断模块面向完整配对块，生成侧使用这些回执核对输入边界。 [重链接契约](https://github.com/lhmax2010/autofdo_bolt_agent/blob/3f9962d160f1614958d5330a1aa7382d289ccc25/workflow/afdo_wf/layout_relink.py#L112-L150) · [构建来源](https://github.com/lhmax2010/autofdo_bolt_agent/blob/3f9962d160f1614958d5330a1aa7382d289ccc25/workflow/afdo_wf/layout_link_provenance.py#L74-L99) · [统计模块](https://github.com/lhmax2010/autofdo_bolt_agent/blob/3f9962d160f1614958d5330a1aa7382d289ccc25/workflow/afdo_wf/layout_inference.py#L59-L135)
- M6 v0.2.2 将 Entry 解释为后内联函数的首次观测，Temporal 对应 IR 插桩，可能观察到之后完全内联的函数。AutoFDO 配置的 Entry 采集使用 C_A；Temporal 的既有 C_U 路线跨配置。J7 的实际采集角色、源码/ISA、Profile 与对应 Release 身份需要联合门禁确认。 [M6 配置设计](https://github.com/lhmax2010/autofdo_bolt_agent/blob/3f9962d160f1614958d5330a1aa7382d289ccc25/docs/workflow/m6/00_design_v0.2.2.md#L41-L81)
