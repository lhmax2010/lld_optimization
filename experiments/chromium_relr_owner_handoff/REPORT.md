# Chromium RELR 覆盖缺口与产品验证交接

日期：2026-12-04。状态：**覆盖缺口已证实；Guard 排除原因 UNKNOWN；Chromium 单包 A/B 尚未执行**。本轮仅整理既有证据和正常构建周期的执行合同，未连接设备、重编译、启动 QuickBuild 或修改 Guard。

## 1. 已知事实与归因边界

| ELF（headed ARMv7l） | Baseline 1247737 / Guarded RELR 1245047 | 普通 `R_ARM_RELATIVE` | `.rel.dyn` | RELR | G0 旧镜像 Idle 映射 |
|---|---:|---:|---:|---|---|
| `/usr/share/chromium-efl/lib/libchromium-impl.so` | 两侧同 SHA-256 `a9bfe6fd60e1fa695904a22fef8fa02f9e79983424f08a715098926f3563b1ad`；120,437,760 B | 933,184 | 7,568,768 B | 无 | PSS 21,840 KiB；Private Dirty 5,808 KiB；可执行映射 RSS 6,940 KiB；1 个进程 |
| `/usr/share/chromium-efl/lib/libv8.so` | 两侧同 SHA-256 `fd40731beda6df0a259a447bea4ec5f0136a3006deab2ab436856c400be566cc`；20,422,004 B | 29,111 | 252,896 B | 无 | PSS 6,892 KiB；Private Dirty 320 KiB；可执行映射 RSS 4,552 KiB；1 个进程 |

数据来自[匹配镜像逐 ELF 配对表](../quickbuild_image_validation/matched_baseline_1247737/relr-elf-pairs.csv)和[G0 报告](../system_runtime_memory_hotspots/g0/run_20261203_root/REPORT.md)。G0 设备文件哈希与上述镜像文件一致，但 G0 是旧镜像的单设备 Idle 观测，**不能解释优化后的 PSS、Private Dirty 或性能**。`.rel.dyn` 包含非相对重定位，表大小不能直接当作 RELR 可节省字节数。Chromium 主库是已知最大的未覆盖相对重定位来源和真实驻留热点；`libv8.so` 排第二，但不与主库同时改变，以维持单变量。

Chromium 源码修订为 `ddd1009452ea79f932dc850582fdaa3e9980effb`，包版本为 `chromium-efl-1.1.144-1.armv7l`。现有[构建日志摘录](../quickbuild_image_validation/p0/chromium_relr_gap/EVIDENCE_EXCERPTS.md)显示 `SOLINK ./libchromium-impl.so`、`SOLINK ./libv8.so` 及安装动作，故该次构建并非仅复制预编译主库。GN 输出 `use_lld=true`，保存源码在此条件下添加 `-fuse-ld=lld`；这只是配置意图，**不是实际 linker 进程身份**。源码中的显式 `--pack-dyn-relocs=relr` 分支要求 `is_chromeos_device`，不能视为 Tizen 链接已启用。现存 Orderfile 证据没有 Chromium 的完整最终 argv 或响应文件；已有真实链接输入属于别的组件。

Guarded RELR [实际补丁摘录](../quickbuild_image_validation/p0/chromium_relr_gap/EVIDENCE_EXCERPTS.md)要求 ARM ELF32LE、共享链接、普通布局、无显式 packing 选择及若干特殊链接选项，并检查链接时**保留的** `libc.so.6` 输入具有 `ld-linux.so.3` 依赖和 `GLIBC_ABI_DT_RELR` 版本定义。镜像输出中的 Chromium DT_NEEDED、loader/libc 兼容信息只证明输出侧事实；不能证明链接输入 libc 的路径、内容或 `isNeeded` 状态。镜像中 loader SHA-256 为 `d7039e125c02fc92c2432474ff50c9f5eb487be08bda8013035677b8803bfe63`，libc 为 `c81b7a9460550c3715e6ffdfd490b1afdb43fa7a4a12244fd1c9833c00d9fe97`；未来单包 A/B 仍需核验当次输入与目标运行环境。

现有证据排除“主库未链接/仅预编译复制”这两个解释；以下原因均为 **UNKNOWN**：实际调用未修改的 LLD 或其他 linker、显式 `nopack`/packing 选项、特殊链接模式或脚本、链接输入 libc 不符合 Guard、`--as-needed` 使 libc 在 Guard 检查时未保留。不能根据同哈希 ELF 反推其中任何一种原因。先按[已有输入请求](../quickbuild_image_validation/p0/chromium_relr_gap/ORDERFILE_INPUT_REQUEST.md)询问是否留存命令；若没有，在 owner 的下一次**正常包构建周期**捕获，不为此单独启动构建。

## 2. Chromium owner 的最小单包 A/B 合同

**阶段 0：准入与排除原因。** 在正常构建周期先保存 Baseline 的完整最终 `libchromium-impl.so` 链接进程 argv、按链接时内容归档并展开的每个 `@response` 文件、实际 `ld.lld` 可执行路径/SHA-256/版本/VCS、GN `args.gn`、Ninja 规则及目标输入清单。可同时保留 `ninja -t commands` 作交叉证据，但它不能替代真实执行进程记录。保存链接输入 `libc.so.6` 路径/SHA-256、`DT_NEEDED`、版本定义、Guard 检查时 `isNeeded` 结果或足以复核该结果的链接输入与顺序，并记录目标 loader/libc 哈希及 ABI。逐项对照 Guard 谓词定位**第一个实际排除条件**；无法证明时保持 UNKNOWN。若发现不兼容 loader/libc、特殊模式或明确 opt-out，停止 Candidate 的显式 RELR 试验，交由 owner 解释该保护条件；不得为触发 Guard 而伪造 libc 依赖或放宽保护。

**阶段 1：冻结输入。** 固定同一源码修订、发行版补丁、spec、GN args、编译/链接输入及其内容哈希、所有依赖 RPM、Clang/LLD 二进制、链接顺序、优化等级、strip/debuginfo 和打包方式。Baseline 使用原有配置；若它自身已有 RELR，则本方案的“新增 RELR”A/B 前提不成立，先重新界定实验。仅针对主库目标生成 Candidate，在最终链接**唯一新增的优化选项**为 `-Wl,-z,pack-relative-relocs`；不同时改变 V8、GC、ICF、LTO、RELRO、页面布局或可见性。保存最小修改 diff。显式选项由 Guard 让位于正常参数解析，所以本实验验证“组件显式 opt-in 的能力与收益”，**不证明 Guarded RELR 全局策略会自动覆盖 Chromium**。

**阶段 2：相同观测条件。** 两侧均保存完整编译与链接日志、实际 argv/rsp 原件及哈希、linker/Clang/libc 输入身份、所有目标输入成员和哈希、产物 ELF/RPM 哈希及 Link Map。若正常配置不生成 Link Map，可在两侧施加相同的仅输出 map 的诊断参数并记录为共同观测条件；另核验此参数未改变 Baseline ELF 的加载内容。若无法证明它无影响，则 map 对照只作诊断，A/B 归因标为受限。记录构建时间、链接峰值 RSS 和 warning；不能以 Ninja 的 `SOLINK` 摘要充当最终 argv。Candidate 必须从实际进程 argv/展开后的 rsp 证明 `-z pack-relative-relocs` 到达预期哈希的 LLD，且没有后续覆盖选项。

**阶段 3：静态正确性与大小。** 比较 ELF/RPM 字节、`.rel.dyn`/`.relr.dyn`、`R_ARM_RELATIVE` 与解码 RELR 目标数、DT_RELR/DT_RELRSZ/DT_RELRENT、`GLIBC_ABI_DT_RELR` 需求。以节内位置、Link Map、对应输入和 ELF32 `REL` 隐式 addend 语义核对重定位目标；检查越界、重复、遗漏及类型误变。重新链接可能改变原始地址，不要求 `r_offset` 数值逐项相同。对未能建立语义等价的组标 `NOT_VERIFIED`，不可宣称全量正确。核对 SONAME、DT_NEEDED、导出符号/版本、PT_LOAD/PT_GNU_RELRO、GNU_STACK、BIND_NOW、TEXTREL 与 W^X；`GLIBC_ABI_DT_RELR` 是预期新增 ABI 需求，其他差异需解释。分别报告主 ELF、主 RPM 与重定位表净变化，不把静态字节或 G0 驻留量换算为 PSS 收益。

**阶段 4：真实业务与停止条件。** 在受控目标设备、相同 loader/libc/镜像和工作负载下，先 loader/dlopen smoke，再由 Chromium owner 覆盖 WRT/webview 页面、JS/V8、网络、媒体、插件与异常路径。记录浏览器进程/子进程的目标库映射 PSS/RSS/Private Dirty/Shared Clean、加载 CPU/耗时、缺页及崩溃/loader 错误；系统 PSS 仅作为辅助指标。若 loader/业务/安全回归、新增未解释 ABI/权限变化、重定位校验失败或身份不匹配，停止推进。缺少实际业务入口时功能状态为 `NOT_TESTED`，不得因静态压缩通过而宣布产品可用。部署属于后续独立授权，本交接不执行。

## 3. CI ELF 覆盖率审计方案（仅设计，未实现）

在已有镜像 inventory 流水线输出**诊断清单**，筛选 ARM ELF32 中未见 `.relr.dyn`/DT_RELR、却有普通相对重定位的文件。按 `R_ARM_RELATIVE × 8 B` 的普通 REL 条目成本和实际 `.rel.dyn` 字节数排序，保留两者，避免把非相对重定位算成可压缩量；跨架构按 ELF 类型选择 REL/RELA 条目大小。合并 hardlink 的同一 inode/文件身份，符号链接指向目标但不重复计量；保留每条路径与所属 RPM。主库和 V8 应在当前证据的榜单中出现。清单阈值、TOP N 和误报容许值由产品/CI owner 冻结，初期只告警，不把“无 RELR”自动判为错误或构建失败。

每条诊断记录至少包含：镜像/源码快照、路径、RPM/owner、ELF SHA、架构、普通相对重定位数与字节、`.rel.dyn`/`.relr.dyn`、解码 RELR 数、DT_RELR、目标 loader/libc 身份、实际 linker SHA、是否本轮重链、Guard 谓词逐项结论与证据路径。没有最终 argv/rsp 或输入 libc 证据时 `Guard_reason=UNKNOWN`，不能从输出 ELF 猜测。允许有 owner、理由和复审期限的排除记录，但不自动改写 Guard 或强制 opt-in。

同时分别报告四种分母：全镜像 ELF 文件数、**已证实符合 Guard 条件**的 ELF 数、普通相对重定位条目/字节总量、实际重链 ELF 数；各自对应 RELR 覆盖数量/字节。`UNKNOWN` 从已证实 eligible 分母中分列呈现，避免虚高的“Guard 覆盖率”。CI 诊断发现候选后只发 owner 审核，不自动启动 QuickBuild 或生成 D2 Patch。

## 4. 当前结论

Chromium 主库是高优先级 RELR 组件实验对象：大量未打包 ARM 相对重定位与同哈希 G0 驻留成本均已证实。**可获得的体积、PSS 和性能收益仍 UNKNOWN；Guard 排除原因仍 UNKNOWN。** 正常构建周期应先收集实际链接与 libc 输入，确认兼容后做主库单变量显式 RELR A/B，并经业务与安全门禁。即使该组件实验成功，也需另行证明 Guarded RELR 自动策略的排除条件和覆盖行为，才能讨论全局策略调整。

执行清单见 [OWNER_CHECKLIST.md](OWNER_CHECKLIST.md)。
