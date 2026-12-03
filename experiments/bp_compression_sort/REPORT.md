# Tizen LLVM/LLD 22.1.8：BP Compression Sort 首轮实验

日期：2026-12-02。结论：**原生 BP 可在 ARMv7l、AArch64 ELF 链接中使用，默认关闭；LWE 有值得进一步验证的压缩收益，nsjail 收益很小。当前不批准全局开启，不宣称运行时/PSS 收益。**

LWE `both` 的统一 strip ELF 减少 32,076 B（0.3183%），ELF xz-5 减少 131,560 B（4.1884%），受控重打包 RPM 减少 130,340 B（3.7665%）。代价是链接中位时间从 0.80 s 到 1.78 s，peak RSS 中位数从 914,384 KiB 到 1,055,100 KiB；另有 ARM thunk unwind 覆盖变化尚待验证。不能把该结果称作发布 RPM、整镜像或真机收益。

## 状态及推荐

| 项目 | 状态 | 依据/边界 |
|---|---|---|
| BP 参数、ARMv7l/AArch64 ELF 支持 | PASS | 原生 22.1.8 汇编/链接合成测试；AArch64 不是完整 Tizen 包测试 |
| 原链接输入及 Baseline 复现 | PASS | 两包每轮 none 未 strip 产物与此前保存版本逐字节一致 |
| nsjail/LWE 四模式 A/B 链接 | PASS | 每模式 3 次，产物各自确定一致；只加一个 BP 模式参数 |
| ELF/受控打包体积 | PASS（实测范围内） | 见下表；不是 GBS 正式 RPM 或镜像测量 |
| 动态 ABI、安全属性、动态重定位 | PASS（静态检查范围内） | 符号/TLS/版本/依赖/权限及 REL 语义核对 |
| ARM unwind 严格一致性 | FAIL（严格比较）；运行影响 INCONCLUSIVE | LWE function/both 的合成 thunk 两个边界点描述变化，保留失败证据 |
| 运行时性能、PSS、业务/安全功能 | NOT_TESTED | 没有执行 ARM 程序、QEMU 或设备测试 |
| 新 LLVM Gerrit proposal | 已准备；提交/分支重定位 BLOCKED | 有独立测试/文档 diff；当前远端 branch head 无法认证核实 |
| 全局/产品发布准入 | BLOCKED | unwind、运行时局部性、当前 Guarded RELR 组合及正式打包仍待验证 |

推荐下一步是 **LWE common 的受限 QuickBuild 包级 `both` 实验**，以 `function` 和已有数据结果作诊断参照，不同时再改其他选项。先解决或明确隔离 thunk unwind 风险，再进入设备。若项目不能接受该未决风险，可优先验证 `data`：压缩 RPM 仅下降约 0.36%，但本轮未观察到代码/thunk unwind 差异。不优先推广 nsjail。

## 1. 输入、默认值和适用范围

- native LLD：`experiments/relr_expansion/{nsjail,lwe}/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0/emul/usr/bin/lld`；`LLD 22.1.8 (compatible with GNU linkers)`；SHA256 `9ecd1893b14dd19d8ffb8b582e48c1a4f1019b45019e1851e227c55b9ba57405`。Clang `clang-22` SHA256 `796d9c4650490199a50af32f3f1d56aa5e37f5516b6c6f959d4995dcd016325f`。
- 源码核对来自已存 Tizen LLVM git `2c661e1c3976c8108987e05049af5cafd665a18d` 的实际 blob；快照在 [source/](source/)。已安装包记录为 llvm/clang 22.1.8-1.6；没有从版本字符串还原二进制的精确源码 commit，二者的完整构建溯源仍 UNKNOWN。这是本次可审查的源码身份，**不表示当前远端分支 head**。二进制版本本身不能证明当前 Gerrit 分支包含哪些后续提交。
- `Options.td` / `Driver.cpp`：`--bp-compression-sort=none/function/data/both`，默认 none，最后一个该选项生效。普通 compression 不要求 profile；它不是 startup profile 优化。编译驱动形式为 `-Wl,--bp-compression-sort=both`。
- `BPSectionOrderer.cpp` 无 ARM/AArch64 特殊禁用；按 `SHF_EXECINSTR` 分代码和数据。候选为有 Defined 符号的普通存活 InputSection；跳过 section symbols、空/丢弃/已折叠节和无内容的 `.bss`。MergeInputSection 不直接参与。粒度是整个**输入节**，不是函数内部基本块，也不是所有 `.rodata` 都能重排；常见 mergeable string 节由另一机制合并。
- 使用 4-byte 内容窗口及末尾字节的 hash/去重和 balanced partitioning 聚合同类节；此源码 hash 不考虑重定位引用目标的语义。BP 的 duplicate 节分组不意味着启用了新的 ICF。
- `.text` 单一大输入节不能被 BP 自动切成多个函数。编译时独立函数/数据节有助于提供粒度，但不是参数能被接受的硬前提。COMDAT/编译器原有 section 拆分也可提供候选。
- ARM/AArch64 probe：默认编译没有 `.text.fun1`/`.data.one`，显式两个 `-f*sections` 后才出现；四种 BP 模式均可链接。新增 lit fixture 的等价命令验证默认/显式 none、选项最后值和 3 code + 2 data sections。

上游功能来源：[LLVM 原始选项提交](https://lists.llvm.org/pipermail/all-commits/Week-of-Mon-20250127/201582.html)。本报告以本地 Tizen 22.1.8 源码为准，没有将后续主线的新选项语义套入旧版本。

### 与既有优化的交互（仅边界核对）

| 机制 | BP 交互和回退风险 |
|---|---|
| GC | 已丢弃节不参加 BP；BP 不会恢复 GC 丢掉的代码。本轮保持原 GC 参数。 |
| ICF | 已折叠代表关系被跳过；仅排序剩余节。地址/布局、thunk 和 unwind 可能变化；本轮没有添加 ICF。 |
| RELR | 数据位置变化可能改变 bitmap 编码密度、文件页及 RELRO 边界。本轮两个 Baseline 不启用 RELR，**没有验证当前 Guarded RELR + BP 组合**；下一轮必须在当前分支用同一默认配置两侧复测。 |
| ThinLTO | 对最终生成的 native input sections 排序；实际粒度取决于 codegen，缓存命中和资源预算需另测。本轮复用原生对象，无新增 LTO。 |
| profile 布局 | Writer 在 BP 开启时走 BP 路径，可能替代已有 call-graph profile 排序；显式 call-graph ordering file 还存在参数冲突检查。不能假定压缩排序改善热路径/I-cache。 |
| ARM EHABI / TLS | 可改变 `.ARM.exidx` 合并、thunk 的地址邻接关系、TLS 初始化数据顺序；需保留输入节身份和 TLS 语义检查。 |

## 2. 实验方法与归因

只读复用两个现有 GBS root、相同依赖、对象/静态库及先前保存的最终 LLD argv。nsjail 39 项、LWE 3,732 项对象/归档身份复核见 `evidence/*inputs.json`；旧依赖/宏/spec/source 证据索引见 [reused-baseline-identities.json](evidence/reused-baseline-identities.json)。没有运行 GBS、编译源包或修改原配置。

bwrap 将旧 root 只读投影为 `/`，唯一工作输出绑定为 `/tmp`（对应本实验目录），隔离 user/PID/network/IPC/UTS，移除 capabilities，禁止网络。native x86-64 loader 直接调用 native LLD/Clang/strip；没有执行 ARM ELF。每次 120 s 墙钟上限；nsjail RLIMIT_AS=2 GiB，LWE 复测两侧 RLIMIT_AS=4 GiB。每次只启动一个链接任务。宿主复测前 MemAvailable 15,799,132 KiB。

共同诊断选项为 `--threads=1 --verbose-bp-section-orderer -Map=... --dependency-file=...`；只改变输出/诊断文件路径及一个 `--bp-compression-sort=`。正常 none 组未加 BP 参数。三轮模式次序为 `none/function/data/both`、反向、`data/none/both/function`。这只是轻量宿主链接测量，不是正式统计试验。

[argv-differences.json](results/argv-differences.json) 逐项验证归一化 argv 只多指定 BP 选项。[execve trace](results/trace/function/execve.txt) 是额外的 nsjail function 实际进程验证，不纳入计时结果。每次工具实际启动命令、map、dependency file、完整 stderr/stdout、native GNU time 均在 `results/<mode>/<round>/` 和 `results/lwe-4g/<mode>/<round>/`。

原 Baseline **未 strip 文件**逐字节复现后，A/B 均用同一 native llvm-strip `--strip-all`，不添加 debuglink。这是本轮统一处理策略，区别于原发行包 strip/debuginfo 流程：nsjail 本轮 Baseline 411,812 B，旧发行包 411,780 B；LWE 本轮 10,078,752 B，旧本地包 10,078,772 B。只在本轮规范化 A/B 内计算收益，不用旧包直接作分母。

RPM 是**受控重打包探针**：从原 runtime RPM 的 payload 提取所有文件，仅更换目标 ELF；同一 payload 顺序/文件元数据、xz `5T`、固定 buildhost、SOURCE_DATE_EPOCH、统一 strip、关闭二次 strip。为了避免执行发行版脚本/生成依赖，本地 probe spec 不包含原 RPM scriptlets、自动 Requires 等元数据，并改为 `*-bp-probe`。这些 RPM **不得安装或发布**，也不等同于 GBS 正式 RPM。完整 spec/命令/log/RPM 均已保存。[package-validation.json](results/package-validation.json) 验证 nsjail 的 9 个、LWE 的 24 个 payload 成员中，仅目标 ELF 内容变化，文件模式/UID/GID/mtime 相同。原 RPM 和生产镜像未改。

## 3. 体积实测

单位 B；所有 Δ = Candidate − Baseline。xz 是单 ELF 的 xz-5，gzip-9 辅助数据在 [sizes.csv](results/sizes.csv)，不是文件系统压缩结果。

### nsjail

| Mode | ELF B | Δ ELF B | ELF xz-5 B | Δ xz (%) | 重打包 RPM B | Δ RPM B (%) |
|---|---:|---:|---:|---:|---:|---:|
| none | 411,812 | +0 | 103,828 | +0 (+0.0000%) | 116,825 | +0 (+0.0000%) |
| function | 411,796 | -16 | 103,700 | -128 (-0.1233%) | 116,673 | -152 (-0.1301%) |
| data | 411,804 | -8 | 103,864 | +36 (+0.0347%) | 116,921 | +96 (+0.0822%) |
| both | 411,788 | -24 | 103,776 | -52 (-0.0501%) | 116,733 | -92 (-0.0788%) |

### LWE common

| Mode | ELF B | Δ ELF B | ELF xz-5 B | Δ xz (%) | 重打包 RPM B | Δ RPM B (%) |
|---|---:|---:|---:|---:|---:|---:|
| none | 10,078,752 | +0 | 3,141,068 | +0 (+0.0000%) | 3,460,521 | +0 (+0.0000%) |
| function | 10,046,688 | -32,064 | 3,041,532 | -99,536 (-3.1689%) | 3,361,601 | -98,920 (-2.8585%) |
| data | 10,078,740 | -12 | 3,128,484 | -12,584 (-0.4006%) | 3,448,157 | -12,364 (-0.3573%) |
| both | 10,046,676 | -32,076 | 3,009,508 | -131,560 (-4.1884%) | 3,330,181 | -130,340 (-3.7665%) |

LWE function ELF 减少 32,064 B，而动态重定位总字节数始终 1,267,904 B；主要是 `.ARM.exidx` 减少 28,736 B 和 `.text` 减少 3,336 B（其余对齐补偿）。both 同时使 `.rodata` 少 18 B、`.data` 多 4 B，最终减少 32,076 B。不是 RELR 压缩。nsjail 动态重定位 71,760 B 不变，both `.text` -20 B、`.data` -8 B，最终 -24 B。

BP 收益主要体现在相似内容相邻后压缩流的变化，不保证原始 ELF 变小；nsjail data 的 ELF 小 8 B，但 xz 大 36 B、probe RPM 大 96 B，**有实测负优化**。不能把单 ELF 压缩量或 probe RPM 差值当成整镜像收益，也不能直接推断 PSS/Private Dirty。

## 4. 链接资源与已发现问题

每格 n=3；原始数据 [resources.csv](results/resources.csv)。GNU time 在 sandbox **内部直接监督 native LLD**，计时不含 strip 和重打包；宿主缓存/调度未完全控制。时间精度 0.01 s，尤其 nsjail 的百分比不稳定，不宜作性能 KPI。

| Package / mode | 链接墙钟中位数 s（min–max） | user+sys 中位数 s | peak RSS 中位数 KiB |
|---|---:|---:|---:|
| nsjail / none | 0.02 (0.02–0.02) | 0.02 | 92,168 |
| nsjail / function | 0.05 (0.05–0.08) | 0.05 | 95,048 |
| nsjail / data | 0.03 (0.03–0.05) | 0.03 | 93,620 |
| nsjail / both | 0.05 (0.05–0.06) | 0.08 | 96,900 |
| lwe / none | 0.80 (0.71–1.29) | 0.74 | 914,384 |
| lwe / function | 1.79 (1.73–2.43) | 2.66 | 1,052,408 |
| lwe / data | 0.81 (0.81–0.90) | 0.94 | 919,940 |
| lwe / both | 1.78 (1.78–2.43) | 2.79 | 1,055,100 |

LWE function/both 链接成本明显上升；both peak RSS 中位数约增加 15.39%，链接墙钟中位数约增加 122.5%。这不是目标程序运行成本。

1. **2 GiB 地址空间预算失败**：首轮 LWE Baseline 成功，function 在 BP 已排序 32,023 个代码输入节后 `failed to open ...: Cannot allocate memory`，当时 peak RSS 818,244 KiB。RLIMIT_AS 是虚拟地址空间限制，不能由此声称物理 RSS 超过 2 GiB，也不是 LLVM 算法一定无法构建。原日志保留在 `results/lwe/`；随后两侧共同采用 4 GiB，三轮全部成功，初始失败不纳入后者统计。
2. **--threads=1 不约束 BP 自有池**：`BalancedPartitioning.cpp` 构造 `DefaultThreadPool`，公共 BP orderer 使用默认 config（TaskSplitDepth=9），没有转交 LLD parallel strategy；trace/CPU time 证实产生额外 worker。未来应以 worker affinity/cgroup/内存/超时共同约束，而不是只信 --threads。未修改宿主设置，也未擅自改 LLVM 并发实现。是否提交独立线程预算修复应另做源码/单元验证，不混入 BP 效果变更。
3. 最初外层 `/usr/bin/time bwrap` 的 `.time` 仅反映 wrapper，RSS 明显偏低，已判定**不可用于链接资源结论**；报告只使用 `.native-time`。初次只读挂载 `/experiment` 不存在导致失败，改绑定 root 内已存在的 `/tmp`，没有修改旧 root。

## 5. ABI、安全、动态重定位及 unwind

[validation.json](results/validation.json) 对两包四模式验证：动态符号名字/绑定/类型/可见性/大小/版本、SONAME、DT_NEEDED 有序列表、GNU version needs、ELF machine/class/flags/interpreter、PT_LOAD 权限/对齐、GNU_STACK、RELRO 对各加载节的完整/部分覆盖分类、BIND_NOW/TEXTREL，另外检查 `.ARM.attributes` 和 init/fini/preinit array 调用顺序。每份完整 section/program/dynamic layout 保存在对应 `elf.json`。同模式三次输出 SHA 一致。

动态重定位按 ELF32 ARM REL 处理，目标与隐式 addend 以 `(对象/归档成员, 输入节, 节内偏移)` 归一化，保持 Thumb 位，不以原始 r_offset 相等作为条件；GLOB_DAT/JUMP_SLOT 比较引用符号，ABS32 保持 S+A，TLS/section-end 另行规范化；ARM TLS_DTPMOD32、TLS_DTPOFF32、TLS_TPOFF32 分别按 module identity 与 TLS symbol/addend 语义处理（[Arm ELF ABI](https://github.com/ARM-software/abi-aa/blob/main/aaelf32/aaelf32.rst)）。nsjail 8,970、LWE 158,488 条动态 REL 记录的类型/数量及语义匹配，详见验证 JSON 的实际计数。没有新增 RELR/DT_NEEDED/版本要求。

LWE 唯一节末指针歧义来自 HTMLEntityTable 的 lowercaseOffset+104：原对象 R_ARM_ABS32 的 addend=35,696，恰为 staticEntityTable 的输入节尺寸，证实是 one-past-end。重排后邻接的下一节不同，但两侧指针仍严格等于该表尾；[one-past-end.json](evidence/one-past-end.json) 保存原对象哈希、类型、节和 addend。没有把‘落入另一节’直接误判为丢重定位。

map 解析固定输入节列，排除非加载 debug 节、TLS NOBITS 与普通地址空间重叠及含 `::(anonymous namespace)` 的符号文本；否则会产生假差异。负例分别破坏 addend、符号可见性、加载权限，比较器能检出。TLS 导出变量以 TLS 对象/块语义核对，不能把 TLS offset 当虚拟地址。

**unwind 尚未整体放行。** `.ARM.exidx` 解码、地址单调性和可执行输入节首尾的 unwind 描述比较保存在 [unwind-checks.json](results/unwind-checks.json)。nsjail 各模式无差异；LWE data 无差异；LWE function/both 原对象代码边界无差异，但合成 `<internal>:(.text.thunk)`（5,148 B）的首尾两个点从 compact `0x80b0b0b0`（实际值见 JSON）变为 CANTUNWIND。现有严格比较测试因此 FAIL，不能删除不利项来宣布全部通过。这不直接证明 BP 链接错误，也不能证明异步信号、异常回溯、采样栈完全兼容；需单独检查 veneer/thunk 与调用者 unwind 行为。当前只验证输入节边界，不声称逐指令完整 unwind 等价。

[tests.log](evidence/tests.log)：7 项测试，其中 6 PASS，严格 unwind 等价 1 FAIL；架构 lit fixture 的等价命令另行通过。动态 ABI/REL 检查的 PASS 不覆盖这个未决运行风险。

## 6. --as-needed：实际覆盖及风险

复用 20261120 Phase 1 的 1,006 份缓存日志，没有重新获取镜像。沿用已审查的 command/config/probe 分类，在新目录增加所需 flags。结果是**可见命令行覆盖**，不是所有已执行命令或最终 ELF 的完备证明。完整行号和原行见 `evidence/flag-command-evidence.jsonl.gz`，汇总 [flag-summary.json](results/flag-summary.json)。

- 6,446 条可见 link command 中，5,941 仅出现 `--as-needed`，149 仅出现 `--no-as-needed`，3 同时出现两者，353 未发现可见证据；427 个包出现某种 as-needed 选项。命令包含该词不等于它对每一个 DSO 均生效，需按选项顺序、push/pop state、响应文件及具体库位置恢复状态。
- LLD 本身 `Config.h: asNeeded=false`，默认 no-as-needed。Tizen 缓存 build.conf 的 `%build_ldflags` 含 `-Wl,-z,relro,--as-needed`。nsjail 和 LWE 本次实际最终 argv 均已启用，因此不是值得‘再次全局开启’的新收益点。
- 合成 ARM constructor-only DSO 静态验证：默认与 `--no-as-needed` 保留 DT_NEEDED；`--as-needed` 移除它。没有执行该 ARM 程序，不能声称运行了构造函数测试；但这是构造函数/注册副作用依赖会被移除的直接链接证据。
- 收益机会限于实际冗余且没有构造函数注册、`dlsym`/RTLD_GLOBAL/weak symbol/插件隐式依赖的 DSO。DT_NEEDED 少一项未必减少运行时驻留：其他库可能仍传递加载它。要先恢复完整依赖闭包及业务/异常路径，再按目标单独试验。默认不建议触碰安全服务或插件框架。

## 7. function/data sections：默认及覆盖

- Clang 无配置 probe（ARMv7a/AArch64 ELF）默认不是 per-function/per-data section；显式开启后可见独立输入节。不能将发行版宏误称为 Clang 内建默认。
- Tizen `%__optflags_toolchain_clang` 已含 `-Os -ffunction-sections -fdata-sections`（[宏摘录](evidence/tizen-flag-defaults.txt)）。缓存 51,978 条可见 compile command 中两选项各 30,141 条（约 58.0%）；454 个有 compile 命令的包中，439 个有相应证据。其余静默编译、响应文件、其他语言/汇编、独立 toolchain 均不能据缺词推断为未启用。997 个包的配置/其他文本出现选项，不算实际编译覆盖。
- 两个受控包实际对象具备拆分节，nsjail BP 候选代码 188、数据 68；LWE 代码 32,023、数据 14,075（含算法分组中的 duplicate sections），均由每模式 verbose log 实证。不重新做 GC/ICF 功能研究。
- 开关可改善现有 GC/ICF/BP 的输入粒度，但会增加对象节头、链接图/重定位管理和内存压力；最终输出节通常重新合并，不是‘一个输入节一个页’。对频繁跨节引用、对齐、相对寻址/ARM unwind 的代码也可能增大最终文件或链接成本。补足缺失覆盖需要包级编译 A/B，不能只重链接现有大节推断收益。

## 8. 其他值得保留的原生功能（源码证据，未宣称收益）

| 功能 | 适用目的与选择 | 当前证据/限制 |
|---|---|---|
| `--compress-debug-sections=zlib/zstd` | 优先考虑调试仓库、符号服务器的存储/传输；原生参数，不改默认。 | Options/Driver 支持；默认不压缩。需验证 Tizen gdb/elfutils、RPM find-debuginfo、dwz、崩溃收集链。发行 ELF 已 strip 时通常不是镜像主收益点。未实测。 |
| `--thinlto-cache-dir` / `--thinlto-cache-policy` | 已有 ThinLTO 构建的增量效率；隔离缓存、固定工具链和 key、记录 warm/cold。 | 源码已有；不为缓存试验新启用 LTO。日志大多数 `-flto` 匹配实际是 `-fno-lto`，不能据关键词宣称普遍使用 ThinLTO。未实测。 |
| `--optimize-bb-jumps` | 当前 ARMv7l 专项不推荐。 | 此版本真正 deleteFallThruJmpInsn 实现只见 X86_64.cpp，且依赖合适基本块输入；不是 ARM 通用开关。 |
| BP worker 预算传递 | 值得单独修复的构建资源问题。 | 已发现独立线程池绕开 LLD --threads 预算；先独立审查/单元测线程预算和确定性，不混入本轮布局收益。 |

不评估用户已分配给其他 Session 的功能，也不调整已存在的 RELR/GC/ICF 默认提交。

## 9. 代码、Gerrit 和 QuickBuild

[proposal/llvm-bp-arm-optin-tests.patch](proposal/llvm-bp-arm-optin-tests.patch) 是**独立 LLVM Gerrit 变更草案**：只新增 ARM/AArch64 BP 参数/默认值回归测试和 opt-in 实验说明，没有修改 LLVM 算法、clang.cfg 或全局 RPM flags。原生功能已足够做试验，不为包装 native flag 另造默认行为。lit fixture 等价命令使用原 native 22.1.8 工具执行通过；没有全量编译 LLVM 或运行完整 check-lld。

目标分支仍为 `sandbox/liushanshan/lld`。本地缓存 ref=2c661e1…；SSH BatchMode 返回 publickey denied，HTTPS 非交互读取要求认证。**未确认当前远端 tip、未改旧 worktree/refs、未提交/推送 Gerrit、没有伪造 Change ID。** 当前分支可能包含后来优化，下一步需要已认证的该分支精确 head；应用草案时保留所有现存提交。详见 [GERRIT_CHANGE.md](proposal/GERRIT_CHANGE.md) 和 [QUICKBUILD_PLAN.md](QUICKBUILD_PLAN.md)。

QuickBuild 首先只针对 LWE common 目标增加 `-Wl,--bp-compression-sort=both`，Baseline 同样采用当前已冻结 LLVM/toolchain/依赖/RELR 状态。不能把本轮旧无 RELR Baseline 与当前 Guarded RELR 镜像直接做差。实验不得先在全局 clang.cfg 添加 BP，不能重用不同 dali-adaptor/source snapshot 的整镜像作纯 BP 收益比较。

## 10. 下一步及复现入口

1. 核对当前目标分支和 QuickBuild toolchain hash；恢复本轮 native ABI/relocation 检查到当前默认组合；固定正式 strip、RPM 配方和镜像压缩配置。
2. 对 LWE function/both 的 ARM thunk/EHABI 变化做静态 veneer 检查及目标 loader、回溯、异常/信号路径测试；未验证前不产品化。data 作为压缩较小的独立参考。
3. 包级 QuickBuild 成功后，才安排真实设备启动/页面加载/JS/媒体/插件、crash stack、PSS/Private Dirty/I-cache/page fault 测试。没有把本轮宿主链接时间当设备性能。

复现顺序（全部从 workspace 执行，仅写本目录；LWE 重放会再次读取现有对象，任何输入不匹配会停止）：

```sh
PYTHONDONTWRITEBYTECODE=1 python3 experiments/bp_compression_sort/scripts/replay.py
PYTHONDONTWRITEBYTECODE=1 python3 experiments/bp_compression_sort/scripts/replay_lwe.py
PYTHONDONTWRITEBYTECODE=1 python3 experiments/bp_compression_sort/scripts/endpoint_evidence.py
PYTHONDONTWRITEBYTECODE=1 python3 experiments/bp_compression_sort/scripts/analyze.py
PYTHONDONTWRITEBYTECODE=1 python3 experiments/bp_compression_sort/scripts/checks.py
```

`checks.py` 当前预计在严格 unwind 一致性项返回非零，详细原因保留在上文。其他 probe、重打包和日志覆盖脚本单独保存在 `scripts/`，均非系统部署工具。原第一阶段和 RELR 证据、gbs_lld.conf、生产库、设备及现有 Gerrit Change 未被修改。所有新增产物在本独立目录。
