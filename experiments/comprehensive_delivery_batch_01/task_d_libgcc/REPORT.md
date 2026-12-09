# Task D — HarfBuzz ThinLTO 新增 `libgcc_s` 绑定机制

**结论：正常的 LLD 符号解析路径已由现有输入的诊断重链证实；不是当前证据下的 LLVM Bug。** 这是兼容性与潜在启动/常驻依赖变化，性能影响未测。没有重建 RPM、改动 LLVM 或连接设备。

## 有界诊断

使用原先 HarfBuzz 8.2.2 Baseline/Candidate 的真实 `execve` 中 `libharfbuzz-subset.so.0.60822.0` 最终 `ld.lld` argv。`replay_diagnostic.py` 将原构建树只读投影到同一隔离根，仅把输出移到本任务目录，并追加 `--trace-symbol=__aeabi_uidivmod`、`--trace-symbol=__aeabi_f2lz` 和 `--why-extract`；两侧退出码 0。原始与诊断 argv、stdout、归档提取记录和诊断 ELF 在 `baseline/`、`thinlto/`，二进制身份见 `artifact-hashes.txt`。原始 RPM 与构建日志未改。

| 阶段 | Baseline | ThinLTO Candidate |
|---|---|---|
| 编译输入引用 | 原生 `.o` 已引用 `__aeabi_uidivmod`、`__aeabi_f2lz` | bitcode 后端产生的 `.lto.*.o` 仍引用这些符号 |
| `libgcc.a` | `_udivsi3.o` 因 `__aeabi_uidiv`、`_fixsfdi.o` 因 `__aeabi_f2lz` 被提取；`--why-extract` 有证据 | 同名成员先作为 lazy definition 可见；本次 `--why-extract` 无成员提取记录 |
| `libgcc_s.so.1` | 共享定义出现，但最终 DSO 无该 DT_NEEDED | 共享定义覆盖默认可见的 lazy 定义，最终 DSO 有 `DT_NEEDED=libgcc_s.so.1` |
| 最终 ABI | 无 `__aeabi_uidivmod@GCC_3.5` / `__aeabi_f2lz@GCC_3.5` 动态未定义需求 | 两项均为动态未定义，要求 `GCC_3.5` |

实际 argv 的顺序为 `-lgcc --as-needed -lgcc_s`。`lld/ELF/Symbols.cpp` 的 `Symbol::resolve(SharedSymbol)` 在旧符号为 lazy 且默认可见时以共享定义覆盖；ThinLTO 后端引用在该解析阶段后仍可指向共享定义。归档里有相应定义并不保证最终从归档提取。此处能证明**这次实际链接的绑定来源**，不能据此推断所有架构/包行为相同。

从已有 HarfBuzz/FFmpeg 15 个 ELF、RE2 1 个 ELF、GStreamer 157 个 ELF 的 A/B 证据，**173 个配对 ELF 中仅 `libharfbuzz-subset` 出现同类新增编译运行库 DT_NEEDED**。这份统计仅覆盖列明的保存产物；其他历史包未在本轮重扫。原始统计见 `existing-pair-runtime-dependency-summary.json`。

在现有 QB 审计器的独立副本中增加 `runtime_dependency_changes`，把 `libgcc_s`/libunwind/Clang runtime 的 DT_NEEDED 以及 GCC/CXXABI/LIBUNWIND 版本需求变化单列为 `CHANGED_REVIEW_REQUIRED`；原有通用 ABI 不一致门禁仍生效，**不会自动判定可接受**。补丁是 `audit_qb_thinlto.patch`，使用真实 HarfBuzz subset 与 GStreamer Core ELF 对运行库变化正反例自测通过，输出 `test-runtime-deps.json`。

**下一步：** HarfBuzz owner 在匹配官方依赖根和稳定设备上核实 loader/`GCC_3.5`、subset 输出、性能与库驻留。可以评估静态归档优先策略，但不应在没有全局 ABI/链接影响评估时直接修改 LLD 的通用符号解析规则。
