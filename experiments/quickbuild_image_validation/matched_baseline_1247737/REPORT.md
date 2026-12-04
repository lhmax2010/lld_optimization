# QuickBuild 1247737 匹配 Baseline：headed ARMv7l 静态验收

**结论（2026-12-03）：Guarded RELR 和 Safe ICF 均在已发布 ARMv7l 镜像中产生了可核验的 ELF 变化。Baseline、RELR、ICF 三张镜像的源码修订、安装包 NEVR/源码身份和规范化镜像配方匹配。RELR 新增 1,329 个使用 RELR 的 ELF，减少 6,783,840 B ELF 文件字节和 6,918,456 B 动态重定位表；Safe ICF 减少 5,569,788 B ELF 文件字节，其中 `.text` 减少 2,613,884 B。两张下载 tar.gz 分别比 Baseline **增加** 117,941 B 和 459,867 B。**这些是静态配对结果；设备内存、性能与正式无回退均未测试。

## 1. 输入身份与可比性

| 输入 | Parent Baseline | Safe ICF | Guarded RELR | 结论 |
|---|---|---|---|---|
| QuickBuild | [1247737](https://quickbuild.tizen.org/build/1247737)；ARMv7l child 1248053，SUCCESSFUL | [1246356](https://quickbuild.tizen.org/build/1246356) | [1245047](https://quickbuild.tizen.org/build/1245047) | 三张已发布 headed ARMv7l 镜像 |
| Base LLVM VCS | `2c661e1c3976c8108987e05049af5cafd665a18d` | `96bcbbe63379f1cb45e1c08f3ff7aa98abcb6a90` | `3bf2e511e562a4b434ebe0cfffc84fb694c897f5` | Base 的 251 项源码中仅 LLVM 修订不同 |
| Unified 源码 | 1,028 项 | 1,028 项，0 修订差异 | 1,028 项，0 修订差异 | 匹配 |
| headed 已安装包 | 1,250 项 | 0 NEVR/源码差异 | 0 NEVR/源码差异 | 匹配；`dali3-adaptor` 均为 `3.0.0-1`、同 VCS |
| glibc | `2.40-1.15`、同 VCS | 同左 | 同左 | 目标 loader/libc 包版本匹配 |
| 镜像配方 | ARMv7l headed | 规范化 snapshot/date 后相同 | 规范化 snapshot/date 后相同 | 匹配 |
| LLVM 构建依赖/宏 | 131 个依赖槽；同 `clang-accel-x86_64-armv7l-0.4-2.2` | 0 依赖槽差异、规范化 flags 相同 | 同左 | LLVM 构建输入证据匹配 |

原始配置/源码差异见 [input-comparability.json](input-comparability.json)、[可比性矩阵](COMPARABILITY_MATRIX.md) 及既有 [Parent Base precheck](../p0/chromium_relr_gap/parent-base-precheck.json)。Baseline QuickBuild 使用的 Profile URL 是 `20261201.022643`，Candidate 是 `20261127.023012`；**Profile URL 不同**，尽管发布源码 manifest、镜像配方和安装包清单匹配。Base 仓库有 746/1,704 个 RPM 归档哈希不同；ICF 还有 5 个 x86_64/noarch NEVR 差异，目标镜像安装清单没有这些差异。发布的 accelerator RPM 版本同为 `0.4-2.3`，归档 SHA 不同；LLVM 编译日志中的实际 accelerator 依赖版本均为 `0.4-2.2`。不能仅因同 NEVR 证明所有下游构建环境逐字节一致。镜像各有 897 个不同哈希的 RPM、353 个完全相同的 RPM；这既包含预期重链，也可能包含构建元数据差异。

**可比性判定：匹配源码/镜像配方/安装包 cohort 可用于最终静态配对；严格全镜像单变量、尤其下载包压缩体积的因果归因仍为 INCONCLUSIVE。** RELR 的 13 个未新增 RELR 但 ELF 哈希改变的文件体积净差为 0；清单见 [derived-summary.json](derived-summary.json)。它们说明同配置下仍存在非目标二进制漂移，不能声称所有哈希差异均由优化造成。旧 Baseline 1246357 不再用于本报告的数值基准。

## 2. 官方校验与扫描范围

Baseline 镜像 `tizen-unified-toolchain_20261203.094314_tizen-headed-armv7l.tar.gz` 来自 [官方 RBS 镜像目录](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261203.094314/images/standard/tizen-headed-armv7l/)，576,876,279 B，SHA-256 `3a47ea9c7ea05c3f9756ecd265694996a04cc52e23e269c1f0ff93f46c536207`，与发布的 `SHA256SUMS` 一致。下载前可用空间约 320 GB。仅新 Baseline 被下载；Candidate 沿用本地已校验归档，SHA-256：ICF `643362c7a9939a2c9a32516f1223e22bf802b2feb638ea52c6871d682ddb8223`，RELR `834bfeea2ba42f26e15bd573282b0861dce05a77c804dd91f6c0397f3bb968a6`。镜像没有挂载到宿主生产文件系统，也没有执行目标二进制。

三张镜像均扫描到 rootfs 2,838 个 ELF 路径，另有 system-data 1 个 ELF；下表及配对 CSV 使用 **rootfs 2,838 条**，同路径、同包、同源码版本，未把独立调试文件计入优化收益。原始官方元数据、校验记录、逐 ELF/RPM 明细和 PT_LOAD 页面口径在本目录；脚本为 [fetch_baseline.py](fetch_baseline.py)、[scan_baseline.py](scan_baseline.py)、[compare_final.py](compare_final.py)、[derive_tables.py](derive_tables.py)。既有 Candidate 不重复下载或扫描。

## 3. 全镜像静态体积与覆盖率

负号表示 Candidate 比 Baseline 小；百分比的分母为 Baseline。同列为观测值，下载 tar.gz 包含多分区及压缩/生成元数据，不能由 ELF 差值推算。

| 指标 | Baseline | Safe ICF 差值 | Guarded RELR 差值 |
|---|---:|---:|---:|
| 下载 tar.gz | 576,876,279 B | **+459,867 B (+0.080%)** | **+117,941 B (+0.020%)** |
| rootfs.img 逻辑长度 | 1,332,543,488 B | −5,513,216 B (−0.414%) | −6,713,344 B (−0.504%) |
| ELF 文件大小合计 | 636,332,664 B | −5,569,788 B (−0.875%) | −6,783,840 B (−1.066%) |
| 已安装 RPM 归档大小合计 | 426,358,696 B | −577,192 B (−0.135%) | −245,073 B (−0.057%) |
| `.text` | 370,476,258 B | −2,613,884 B | 0 B |
| `.data.rel.ro` | 12,041,332 B | −23,668 B | 0 B |
| `.rel.dyn` | 20,897,352 B | −42,952 B | −7,106,824 B |
| `.relr.dyn` | 0 B | 0 B | +188,368 B |
| 全部动态重定位节 | 24,602,240 B | −42,952 B | −6,918,456 B (−28.121%) |
| PT_LOAD `p_filesz` 合计 | 626,581,450 B | −5,569,780 B | −6,851,896 B |
| PT_LOAD 文件跨度容量（4 KiB 页求和） | 161,314 页 | −1,360 页 | −1,661 页 |
| PT_GNU_RELRO 虚拟跨度容量（4 KiB 页求和） | 5,979 页 | −11 页 | −6 页 |
| RELR ELF | 0 | 0 | **1,329** |

PT_LOAD/RELRO 页是按每个 ELF 的虚拟地址跨度分别取整后相加的**静态容量**，不是实际 RSS、PSS 或唯一物理页；共享库多进程映射不能重复折算为系统节省。Rootfs 为 ext4 镜像逻辑文件长度，不是文件系统已用块数。RPM 归档总量来自对应已安装包的仓库元数据，不代表镜像内部存放了这些 RPM。两张 tar.gz 负优化说明本轮**没有测得下载镜像压缩体积收益**。

配对细表：[ICF ELF](icf-elf-pairs.csv)、[RELR ELF](relr-elf-pairs.csv)、[ICF RPM](icf-rpm-pairs.csv)、[RELR RPM](relr-rpm-pairs.csv)、[页面](pt-load-page-pairs.csv)、[汇总](final-comparison-summary.json)。两方向 ELF 体积前 30 已导出 `icf-top30-elf-decreases.csv`、`icf-top30-elf-increases.csv`、`relr-top30-elf-decreases.csv`、`relr-top30-elf-increases.csv`。

## 4. RELR 与 ICF 的直接生效证据

**RELR。** Baseline 0 个 RELR ELF，Candidate 1,329 个；所有新增 RELR 文件的 ELF 字节差合计恰为 −6,783,840 B，动态重定位节差恰为 −6,918,456 B。Baseline 有 2,303,748 个普通相对重定位；Candidate 有 1,415,395 个普通相对重定位加 888,353 个 RELR 解码目标，合计仍为 2,303,748。**每个**同路径 ELF 的相对目标总数均守恒。1,329 个 RELR ELF 均有 `GLIBC_ABI_DT_RELR` 版本需求；Baseline 为 0。扫描器没有发现 RELR 编码格式错误。`readelf -Wr` 独立解码复核的五个重点组件中，geocoding、gRPC、TFLite、nsjail 的节内目标/隐式 addend 语义和非相对重定位语义均匹配；LWE common 的目标总数、解码和非相对语义匹配，但有 **1,180 个节内 offset/addend 语义项未匹配**，故为 `NOT_VERIFIED`，不能宣称全镜像重定位语义已验证。见 [matched-focus-relocation-semantics.json](matched-focus-relocation-semantics.json) 和保留的独立 readelf 原始输出。重新链接改变地址，未按原始 `r_offset` 强求一致。

**Safe ICF。** 855 个 ELF 哈希变化，561 个 `.text` 缩小，没有 `.text` 增大；LWE common-impl `.text` 减少 316,652 B、ELF 减少 748,952 B。基于本次 Baseline 官方 debuginfo RPM 与既有 Candidate debuginfo，两个 `.gnu_debuglink` CRC 均验证通过；LWE 中 **994 组** Candidate 相同函数地址对应 Baseline 不同地址，涉及 6,863 个函数名，是实际折叠证据，而非仅据文件大小推断。见 [icf-lwe-fold-summary.json](icf-lwe-fold-summary.json) 和 [folded symbol groups](icf-lwe-folded-symbol-groups.csv)。该证据只覆盖一份 DSO，不能换算整镜像精确折叠字节。

ICF 的 `.data.rel.ro` 合计少 23,668 B；按节跨度合计少 8 页。LWE common-impl 为 660,160→641,560 B，目标重定位 156,684→152,124，目标页 162→158，RELRO 覆盖页 165→160，PT_LOAD 文件跨度 2,513→2,331 页。另 35 对保存原始 ELF 可核对该节目标，其他配对的节内目标为 `UNKNOWN`。此处页数仍是静态布局，并非设备 Private Dirty 改善。见 [icf-relro-page-pairs.csv](icf-relro-page-pairs.csv)。

重点文件：RELR geocoding −3,048,140 B、LWE common-impl −1,233,888 B；ICF LWE common-impl −748,952 B、USD `libusd_usd.so` −351,392 B。Chromium impl 在三张镜像哈希相同，933,184 个普通相对重定位的覆盖缺口仍在；其原因沿用既有专项结论，不阻塞已生效文件的验收，也不在本轮重查或重编译。

## 5. ABI、安全、构建回归与 GC 结案

对 2,838 个路径的静态比较：SONAME、DT_NEEDED、导出符号签名、版本定义、GNU_STACK、RELRO/BIND_NOW、TEXTREL、W+X 和 PT_LOAD 权限均无非预期差异；RELR 唯一允许的新版本需求为 `libc.so.6:GLIBC_ABI_DT_RELR`。`/usr/lib/ld-linux.so.3` 与 `/usr/lib/libc.so.6` 在三张镜像分别具有相同 SHA-256；loader 为 `d7039e125c02fc92c2432474ff50c9f5eb487be08bda8013035677b8803bfe63`，libc 为 `c81b7a9460550c3715e6ffdfd490b1afdb43fa7a4a12244fd1c9833c00d9fe97`。这只是静态 ABI/硬化检查，组件功能、loader 行为和安全负例需设备验证。RELR/ICF 两项 QuickBuild 已成功发布，未发现这两张目标镜像缺包；完整下游链接 warning 归因不在本次自动化镜像扫描范围内。

Guarded GC [1246354](https://quickbuild.tizen.org/build/1246354) 没有 headed ARMv7l 镜像；ARMv7l 包构建成功，AArch64 enlightenment `%check` 问题沿用既有结案。仅对已保存的五个 GC RPM 下载**匹配 Parent**五个 RPM，以发布 primary SHA 校验后流式比较 39 个 ELF：五包同源码 RPM/NEVR，GC RPM 大小合计 **+2,884 B**，ELF 合计 **−176 B**，29 个 ELF 哈希相同；geocoding −80 B、libphonenumber −96 B（`.text` −16 B）。这两个文件的版本需求变化使严格 ABI 一致性不成立，且最终 GC 默认路径的实际 argv 仍缺失，所以不能将 −176 B 因果归于 GC，不能宣称 GC 镜像收益。详见 [gc-rpm-sources.json](gc-rpm-sources.json) 和 [gc-rpm-elf-pairs.csv](gc-rpm-elf-pairs.csv)。**GC 本轮结案，不触发新 QuickBuild。**

## 6. G0 暴露量与真机准入

既有 G0 在当前设备旧镜像的三轮 Idle 中测得 Chromium impl 映射 PSS 21,840 KiB、代码映射 RSS 6,940 KiB，但该 ELF 在 Baseline/RELR/ICF 三张新镜像相同，因此它是覆盖缺口，不是本轮 A/B 的潜在收益来源。`libcoreclr.so` G0 为 2,546 KiB PSS，当前设备 SHA 与新 Baseline 精确匹配，静态 RELR ELF −158,784 B、ICF `.text` −73,544 B；`libclrjit.so` 为 1,345 KiB PSS且精确匹配，分别 −18,508 B、−40,328 B。它们是 Idle 测量优先对象，但 G0 的值不是 Candidate 效应。其余 G0 TOP30 多数 SHA 不匹配，不能把旧设备的驻留量直接用于新镜像收益推断。逐路径核验见 [g0-exposure-top30.csv](g0-exposure-top30.csv)。

geocoding、LWE common、nsjail 在 G0 Idle 三轮均**未映射**；须分别在号码解析、Web UI/页面加载、nsjail 安全功能业务场景测其目标映射 PSS/RSS、加载 CPU/缺页及 ICF 代码驻留与 `.data.rel.ro` 页。System PSS/Private Dirty/Shared Clean/SwapPss/MemAvailable 保留系统级辅助指标；不把静态页容量当作观察值。执行前必须冻结三张镜像身份、loader/glibc、业务负载、刷机/恢复步骤和安全门禁。详细清单见 [DEVICE_ADMISSION.md](DEVICE_ADMISSION.md)。

**准入结论：静态证据足以进入有回滚方案的真机 A/B 准备；本轮没有设备部署授权，不执行刷机。** 部署所需三张镜像是本报告的 Parent Baseline 1247737、Safe ICF 1246356、Guarded RELR 1245047，均为 headed ARMv7l。不得将 GC 1246354 列为可部署镜像。LWE addend 语义未验证应在正式部署前由 linker/组件 owner 检查，或在受控设备功能/loader 测试中作为显式阻断门禁。

| 门槛 | 状态 |
|---|---|
| BUILD_IDENTITY | PASS：三张镜像发布且 Baseline 官方 SHA 通过；逐目标实际 linker 哈希非全覆盖 |
| BASELINE_COMPARABILITY | PASS（源码/配方/NEVR 匹配）；严格字节级单变量 INCONCLUSIVE |
| GUARDED_RELR_COVERAGE | PASS：1,329 个新 RELR ELF；Chromium 缺口保留 |
| IMAGE_SIZE_OPTIMIZATION | FAIL：两张下载 tar.gz 均小幅增大 |
| ELF_SIZE_OPTIMIZATION | PASS：ICF −5,569,788 B；RELR −6,783,840 B |
| RELOCATION_VALIDATION | INCONCLUSIVE：全量格式/目标数通过，LWE addend 语义未匹配 |
| ICF_FOLDING | PASS：LWE 994 组验证；全镜像精确折叠覆盖率 UNKNOWN |
| ABI_COMPATIBILITY | PASS（静态） |
| SECURITY_COMPATIBILITY | PASS（静态扫描属性）；运行安全 NOT_TESTED |
| BUILD_REGRESSION | PASS（两张目标镜像发布）；完整 warning 根因覆盖 INCONCLUSIVE |
| RUNTIME_MEMORY / RUNTIME_PERFORMANCE / FORMAL_NO_REGRESSION | NOT_TESTED |

## 复核命令与限制

```bash
python3 experiments/quickbuild_image_validation/matched_baseline_1247737/input_matrix.py
python3 experiments/quickbuild_image_validation/matched_baseline_1247737/compare_final.py
python3 experiments/quickbuild_image_validation/matched_baseline_1247737/derive_tables.py
python3 experiments/quickbuild_image_validation/matched_baseline_1247737/matched_focus_semantics.py
python3 experiments/quickbuild_image_validation/matched_baseline_1247737/matched_icf_symbol_evidence.py
python3 experiments/quickbuild_image_validation/matched_baseline_1247737/gc_matched_rpm.py
```

`fetch_baseline.py` 会下载已指明的 Baseline 产物；复核已保存证据时无须重跑。`scan_baseline.py` 需要本地已校验 tar.gz。原始 tar.gz、提取的 ELF、RPM、完整细节 JSON 和日志仅在 workspace 保留；GitHub 发布脱敏报告、摘要、配对 CSV、脚本和 SHA 清单。没有修改旧报告、GBS 配置、Gerrit、设备或生产镜像。
