# ThinLTO ABI 风险账本（本轮更新）

| 包/范围 | 已证实变化 | 消费者与证据边界 | 状态 / owner 动作 |
|---|---|---|---|
| GStreamer 1.24.11 `libgstcuda` | Candidate 少一个 `WEAK DEFAULT FUNC` 导出 `_ZNSt8__detail18__to_chars_10_implIjEEvPcjT_`；`GLIBCXX_3.4.30` 需求消失。两侧 SONAME、DT_NEEDED 未变。 | 157 个本包 ELF 无该符号导入；现有 Baseline 镜像 DT_NEEDED 索引中对 `libgstcuda-1.0.so.0` 的直接消费者为 0；镜像安装该 DSO。动态符号查找、SDK/外部模块未覆盖。 | **STRICT_ABI_DIFF / BLOCKED**。GStreamer owner 审查公开合同及真实插件消费者。 |
| Dali3 adaptor 3.0.0 | 匹配 459 项依赖的 ThinLTO RPM A/B 有 10 个配对 ELF；五个 DSO 合计丢失 326 个弱动态导出（311 FUNC、15 OBJECT，291 个唯一名称），强导出无变化；SONAME、DT_NEEDED 和导入版本需求相同。 | [保存记录复核](../../friday_delivery_2026_12_09/dali3-thinlto-abi-summary.json)显示本包 10 个 ELF 对丢失名称的直接导入为 0；外部 SDK、`dlopen`/`dlsym` 和插件消费者未闭合。主 RPM +31,088 B。 | **STRICT_ABI_DIFF / BLOCKED**。Dali owner 审核弱符号公开合同及 UI/图形消费者；首轮保持 package opt-out。 |
| HarfBuzz 8.2.2 subset | ThinLTO 新增 `libgcc_s.so.1` 和 `GCC_3.5` 需求。 | 已有 RPM pair；本轮任务 D 直接诊断重链确认归档 lazy 定义、LTO backend 引用和共享库绑定。旧依赖根未严格匹配 2026-12-03 官方快照。 | **RUNTIME_DEPENDENCY_CHANGED**。设备 loader、消费者和性能准入仍待验证。 |
| libphonenumber 7.0.6 | 先前 ThinLTO A/B 有 332 个弱动态导出差异。 | 外部消费者闭包未完成。 | **OPT_OUT**，owner ABI 审核前不启用。 |
| LWE 旧实验 | 弱符号/OBJECT 与实际 1.6.0 镜像版本不一致。 | 旧对象实验不能外推当前包。 | **OPT_OUT**，同版本 ABI/业务验证前不启用。 |
| 公开静态归档生产包 | bitcode/mixed 成员可能改变 GNU 工具和消费者合同。 | 官方仓库交付清单已有；当前未对未来 QB 产物逐个证明 native。 | **OPT_OUT**，实际重建集合和归档成员检查前不启用。 |

本账本的“零直接消费者”只来自已有静态索引，不能证明动态插件调用安全。任何 ABI 差异都不得用体积收益抵消。
