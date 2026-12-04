# Safe ICF ARM EHABI 正确性审计

**结论（2026-12-04）：LLVM/LLD 22.1.8 的 ARM Safe ICF 存在已证实的 EHABI 保护缺口。**相同机器码、相同代码重定位但不同 `.ARM.exidx` 展开语义的函数可以被折叠；被丢弃函数的 EHABI 记录随之消失。最小 ARM 合成程序在同一 QEMU/loader/sysroot 下 `--icf=none` 正常跨函数捕获异常（exit 0），`--icf=safe` 折叠后 `good` 变为 CANTUNWIND，异常未被捕获并 SIGABRT。**Safe ICF 产品推广应暂缓，需修复并回归。**目前没有证据表明已发布镜像中的 LWE 业务发生了错误 handler 或异常展开故障；镜像其余内部折叠组大多缺少符号与逐组记录，保持 UNKNOWN。本轮未连接设备、重编整镜像、修改 LLVM 或启动 QuickBuild。

## 输入、范围与覆盖率

使用已保存的 matched Baseline QB 1247737、Safe ICF QB 1246356 的配对表和镜像归档；只在本实验 `scratch/` 中只读解包两份 `rootfs.img`，用 `debugfs` 对 855 对内容变化 ELF 逐文件导出并校验全部 **1,710 个 SHA-256** 与既有配对记录相符。这包括全部 **561 个 `.text` 缩小**的 ELF，以及 `.text` 不变但 ELF 哈希变化的 **294 对**；另有 1,983 对 `.text` 不变且整 ELF 哈希相同，无新增文件级变化。所有 855 对的源码包身份相同，但既有可比性报告仍标注 Base 环境差异，不能将每个字节变化都严格归于 ICF。完整选择、结构和证据范围见 `selection.json`、`elf-coverage.csv`、`ehabi-structure.csv`、`coverage-summary.json`。

| 审计层级 | 覆盖 | 结果及限制 |
|---|---:|---|
| 全部配对 ELF | 2,838 | 561 对 `.text` 缩小，2,277 对 `.text` 不变 |
| 内容变化的 ARM ELF，双侧 hash 校验 | 855/855 对 | 1,710/1,710 个导出文件与先前 SHA-256 匹配 |
| `.ARM.exidx` PREL31、顺序、目标和 extab 引用结构 | 855/855 对 | 两侧均 `STRUCTURE_PASS`；**不代表语义等价** |
| 内部函数折叠组的 debuginfo 级对比 | LWE 一份 DSO，既有 994 组 | 直接复用既有审计；其余 ELF 无同等 debuginfo/折叠记录 |
| 新增本轮可证明的非 LWE 函数折叠组 | `mdnsd` 六组 | 基于 Candidate 同地址、Baseline 不同地址，六组均 CANTUNWIND→CANTUNWIND |
| `.text` 不变但 ELF 内容变化 | 294 对 | 未证明新函数折叠；270 对 `.ARM.extab` 缩小、3 对 `.ARM.exidx` 缩小，仅说明元数据/布局改变 |

855 对中 850 对只剩 `.dynsym`，4 对无可用函数符号表，只有 `mdnsd` 保留 `.symtab`。因此“未检测到新共享地址”不能作为“未发生内部 ICF”的证据。`.text` 不变的 294 对已按导出符号扫描；没有发现可证明的**函数**新折叠组。`.ARM.extab` 缩小可能来自元数据折叠或布局差异，不能当作代码函数折叠证明。其余 560 个 `.text` 缩小 ELF 的逐组 EHABI/LSDA 语义状态为 **UNKNOWN**；本次有界审计不为覆盖率无限下载 debuginfo 或重链组件。

结构检查仅验证输出 `.ARM.exidx` 长度、条目顺序、PREL31 指向可执行文件范围、extab 引用落在可加载 `.ARM.extab` 范围。它不检查被折叠函数应保留哪一条 unwind/handler。合成错误产物本身也通过该结构检查，说明格式正确不等于异常语义正确。

## LLD 22.1.8 源码路径

官方 [ICF.cpp，llvmorg-22.1.8](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/ICF.cpp) 的 `isEligible`（约 161–174 行）跳过 `SHF_LINK_ORDER` 节本身；`equalsConstant`（约 316–334 行）比较候选节的 flags、大小、内容与其显式重定位。`run`（约 465–476 行）只根据 `.eh_frame` 中带 LSDA 的 FDE 给代码节唯一类号；约 545–552 行折叠代码后把其依赖节标死。这里没有把 ARM `.ARM.exidx`/`.ARM.extab` 的有效 unwind、personality、LSDA 与代码节等价性关联。原始 tag 文件 SHA-256 为 `f46336c74930c179a0631eb38e82ea9512d7419f7fee3c45320bff95faf66a70`。

[SyntheticSections.cpp，llvmorg-22.1.8](https://github.com/llvm/llvm-project/blob/llvmorg-22.1.8/lld/ELF/SyntheticSections.cpp) 约 4017–4237 行显示 `.ARM.exidx` 合成节从仍存活的可执行节和 dependentSections 重建，可合并相邻同值记录，但不会恢复已因 ICF 被丢弃的函数原 EHABI 语义。其源码 SHA-256 为 `d72ae89b043466e8cfba2a8b3cd4444ee5b23057b099769eb7d4f04807d19cb`。QuickBuild 1246356 的 LLVM VCS 记为 `96bcbbe63379f1cb45e1c08f3ff7aa98abcb6a90`；本轮未取得该 downstream commit 的 `ICF.cpp` 原文，故“与 upstream tag 完全同字节”是 **UNKNOWN**。但已发布 LWE 的混合 EHABI 折叠和本次 exact 22.1.8 linker 合成复现共同支持该路径存在实际产品风险。

## 实际折叠组的 EHABI 分类

**LWE common-impl：直接复用既有 994 组审计，不重跑。**其中 959 组 Baseline 成员的规范化 EHABI 签名相同，35 组不同；184 组包含 generic personality/LSDA 成员，既有审计未发现这些组内部签名分歧。签名纳入 unwind 指令、personality、LSDA call-site、action chain 和 catch type table 目标；该分析仍只覆盖有名函数和可解析格式，不代表整个 DSO 的异常安全证明。35 组均为 CANTUNWIND 与可展开记录混合：

| 既有分类 | 组数 | 本轮判断 |
|---|---:|---|
| 保留 CANTUNWIND，代码无直接 BL/BLX | 22 | **潜在展开语义冲突**；叶函数缺少 C++ throw 不等于异步回溯安全 |
| 保留 CANTUNWIND，代码有调用 | 3 | **潜在展开失败**；既有三个直接调用目标未发现可抛 C++ 异常，不能证明所有路径安全 |
| 保留可展开记录，Baseline 含 CANTUNWIND | 10 | **展开策略改变**；具体运行影响 UNKNOWN |

35 组逐项见 `exception-groups.csv`，原始 994 组及 survivor 记录仍在用户提供的 `/home/linhao/lss/LLD_Image_Check/results/2026-12-03-safe-icf-ehabi-fold-audit/`；本目录 `evidence/lwe-existing/` 仅保存逐字节副本供 GitHub 复核，原件的内容和哈希未修改。没有证据把这 35 组标为现网实际错误，也不能因 3 个调用目标当前看似不抛异常就宣布完整安全。

**非 LWE：**`/usr/sbin/mdnsd` 的 6 个新共享地址组由原 `.symtab` 可证明是 Candidate 合并、Baseline 分离；各组 Baseline 成员 EHABI 均为 CANTUNWIND，Candidate 对应地址也均为 CANTUNWIND，无 personality、handler 或 LSDA 的语义分歧。条目有效 PREL31 与顺序已验证，归类为**已证实等价展开**。`mdnsd-ehabi-groups.csv`、`mdnsd-group-semantics.csv` 与 `observed-fold-groups.csv` 保存证据。其他 `.text` 缩小 ELF 缺少足够组成员身份，不能由 `.ARM.exidx` 或 `.ARM.extab` 文件大小变化判断异常处理表是否被错误丢弃；分类为 **证据缺失/UNKNOWN**。同地址但 Baseline 本已同地址的符号未计为新折叠。

## 最小复现：Safe ICF 导致真实异常传播失败

`synthetic/` 中两个隐藏 Thumb-2 函数 `bad`/`good` 的机器码与对 `callee` 的 `R_ARM_THM_CALL` 相同。`bad` 的 `.ARM.exidx` 是 CANTUNWIND；`good` 的指令恢复 LR。`throw-test.cpp` 从 `callee` 抛出 `int`，`main` 跨 `good` 捕获。为了仅测试 Safe ICF 地址不显著准入路径，`omit_good_addrsig.py` 只在合成调用方 object 的 `.llvm_addrsig` 中去掉 `good` 索引，不改代码、异常表或重定位；这不是实际 Tizen 编译参数的推断。两次最终链接输入一致，唯一语义选项是 `--icf=none`/`--icf=safe`，分别输出独立 ELF 和 link map。使用的 native Clang/LLD 22.1.8 哈希与已验证 GBS 环境相同；宿主启动 LLD 时为缺失的 `libxml2.so.16` 使用隔离目录中的宿主 `libxml2.so.2` 链接，见 `synthetic/REPLAY.md`，不是原 QuickBuild 链接环境。

| 合成 ARM 结果 | `--icf=none` | `--icf=safe` |
|---|---|---|
| `good` 与 `bad` 地址 | 不同 | 相同；link log 记录 `.text.good` 被移除 |
| `good` 的有效 EHABI | `0x808400b0`，恢复 LR | CANTUNWIND |
| 同一 QEMU ARM / Baseline loader+libc 运行 | exit 0，异常被捕获 | SIGABRT（Python `-6`），`terminate called after throwing an instance of 'int'` |
| 输出 `.ARM.exidx` 格式检查 | PASS | PASS，仍有**语义错误** |

QEMU 为宿主 `qemu-arm-static` 5.2.0，SHA-256 `cdfc34eccbfd6d46bca8983713845aa04bfb9c5505abb6e6ae6ea85bed6ef22e`。两次测试均限时 10 秒、禁用 core dump；结果、ELF 和库哈希见 `synthetic/runtime-results.json`。这是**真实合成程序的异常失败证明**，不是已发布镜像组件发生业务错误的证明，也不是 RPi4 产品级验证。

## 修复方向、收益代价与 lit 回归

需要修复 LLD 的 ARM EHABI ICF 等价性，**不能仅依赖 `.eh_frame`/LSDA 保护**。最低风险的紧急保守方案：在 ARM 的 ICF eligibility 中，使附属 `.ARM.exidx` 不是可确认的单条 CANTUNWIND 的可执行输入节保持唯一；对于多条条目、extab 引用、未知关联或无法解析的 EHABI，一律不折叠。显式 CANTUNWIND 与链接器合成 CANTUNWIND 的组可在确认相同语义时继续折叠。这样覆盖当前合成失败路径，但会损失大量合法的可展开函数折叠。更有价值的正式修复是让 ARM 的 ICF 等价类包含规范化 EHABI unwind 指令、personality、LSDA/handler 及其重定位目标，并在不可解析时保守退出；需由 linker owner 设计与审查，不能仅比较原始地址/字节。

对已审计 LWE 符号组按 Candidate 函数大小计算：若仅将 35 个混合签名组分成两个 EHABI 等价类，额外函数体的**粗略代理值**为 **878 B**；若保守跳过所有含可展开成员的已符号化折叠组，可能失去约 **292,874 B** 名义函数体折叠，接近该 ELF 观察到的 `.text` 缩小 **316,652 B**。这些数值不含对齐、重定位、extab 和未命名函数，**不是修复 Patch 的实测体积变化**。全镜像 561 对 `.text` 缩小合计 2,613,884 B 是变化规模上界，也不全可归因于 ICF；必须在修复后做受控包级 A/B 才能量化真实代价。

`proposed-lit/arm-icf-ehabi.s` 给出待修复后落地的最小 lit 用例：相同代码/重定位但 CANTUNWIND 与可展开记录不同，`--icf=safe` 后须保留 `good` 的 `0x808400b0` unwind。当前 22.1.8 应失败。回归集还应覆盖两组相同 EHABI 可继续折叠、不同 inline unwind、不同 personality/handler、不同 LSDA catch 表、extab/relocation 不可解析时保守退出、`--icf=all` 同路径，以及 ARM/非 ARM 架构边界。本轮只提交**建议测试**，没有修改 LLVM Gerrit、运行 patched lit 或量测修复后收益。

## 门禁与下一步

| 项目 | 状态 |
|---|---|
| 22.1.8 源码缺口与合成异常传播失败 | **CONFIRMED** |
| 855 对输出 EHABI 结构合法性 | **PASS（仅格式）** |
| mdnsd 六组可见折叠 EHABI 等价 | **PASS（仅六组）** |
| LWE 994 组实际异常处理等价 | **INCONCLUSIVE**，35 组签名混合，未见实机业务错误 |
| 其余 560 个 `.text` 缩小 ELF 内部折叠语义 | **UNKNOWN** |
| `.text` 未缩小但内部函数确实新折叠 | **UNKNOWN**；可见符号未检出，元数据缩小不能替代证据 |
| Safe ICF 产品化 EHABI 门禁 | **BLOCKED**，须修复并完成回归 |

下一步由 LLD owner 用精确的 Safe ICF 下游源码确认缺口和保守修复边界，先使合成复现与 lit 通过；再对 LWE、mdnsd 和少量高收益包重链，比较新增/丢失折叠组、EHABI 语义、ELF/RPM 净体积与异常功能。设备端需在相同镜像和业务条件下验证 C++ throw/catch、异步回溯与 EHABI 相关功能，既有安全服务阻塞仍需独立关闭。**在此之前不要将 Safe ICF 作为产品默认项。**

## 复核命令与文件

```sh
python3 experiments/safe_icf_ehabi_image_audit/extract_inputs.py
python3 experiments/safe_icf_ehabi_image_audit/scan_groups.py
python3 experiments/safe_icf_ehabi_image_audit/check_ehabi_structure.py
python3 experiments/safe_icf_ehabi_image_audit/mdnsd_survivor.py
python3 experiments/safe_icf_ehabi_image_audit/summarize.py
python3 experiments/safe_icf_ehabi_image_audit/synthetic/run_runtime.py
readelf --unwind experiments/safe_icf_ehabi_image_audit/synthetic/none-nosig
readelf --unwind experiments/safe_icf_ehabi_image_audit/synthetic/safe-nosig
```

`synthetic/REPLAY.md` 说明源、工具、`.llvm_addrsig` 控制、完整 linker argv、QEMU 环境及限制；`evidence-sha256.json` 固定本轮与既有审计输入身份。原始镜像、855 对 ELF 与工具缓存均保留在本 workspace，未上传到 GitHub。新报告、代码、CSV、最小合成 ELF/日志与精选证据可提交 GitHub main。
