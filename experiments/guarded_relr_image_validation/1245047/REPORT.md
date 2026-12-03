# Phase 4A — QuickBuild 1245047 Guarded RELR

**已取得真实镜像数据：Guarded RELR 已在 Candidate 生效；但缺少严格匹配的非 Guarded Baseline，本轮不能给出纯 RELR 的整镜像收益或 No-Regression PASS。**

## 优先结论

1. **生效**：Candidate rootfs + system-data 中 1,329 个 ELF 有 RELR，全部声明 GLIBC_ABI_DT_RELR；11/27 参考镜像为 0。另有 44 个启动 initramfs 的 RELR payload 副本，不能重复计作独立组件。旧 Phase 1 的 16 个是 11/20 快照，本轮未混用该数。
2. **实际对象数**：1,329 个 runtime-rootfs ELF 采用压缩，其中同路径新增 1,325 个、另 4 个是新版本路径。全归档含启动副本为 1,373 个 RELR ELF payload。
3. **下载镜像没有下降**：575,507,177 → 576,994,220 B，增加 1,487,043 B（+0.2584%）。rootfs.img 逻辑长度减少 16,756,736 B。均为跨构建实测，非 RELR 因果收益。
4. **Runtime-rootfs ELF 总大小减少 16,295,600 B，动态重定位表减少 6,930,744 B**。全归档含 initramfs 副本的合计另见尺寸表，避免混淆运行时唯一文件与启动包副本。
5. 大幅绝对缩小来自 libgeocoding、LWE 及 TOP 30 中其它组件；不能只按大小证明归因。重点结果见 focus-components.md。
6. **有体积增大对象**：219 个同路径 ELF 增大，gRPC +75,692 B、TFLite +34,100 B，尽管二者启用 RELR。总 RPM 包字节也增加 567,439 B。
7. 发布构建成功、RELR 格式未发现错误、静态关键安全标志未发现新回退；**ABI 与完整重定位语义仍未通过全镜像验收**，见 regressions.md。
8. 本地实际 patch 的架构/共享链接/兼容 glibc/显式 opt-out 策略符合受限设计；1329 个新对象符合可观察的必要条件。缺少逐 ELF 完整 argv/response file，不能声称全部 Guard 条件覆盖率 100%。
9. **值得继续受控真机探索，但不应将当前两张镜像用作纯 RELR 整机收益验收。** 先取得下述 parent-only 匹配镜像并完成 ABI 差异复核；功能 smoke 可另行授权。本轮未连接、刷写或修改 RPi4。

## 状态

| Validation | Status | 范围 |
| --- | --- | --- |
| BUILD_IDENTITY | PASS | 镜像、清单、LLVM VCS/RPM、accelerator 代码身份已关联；逐进程 execve 路径 UNKNOWN |
| BASELINE_COMPARABILITY | BLOCKED | 11/27 参考镜像不是 parent-only Baseline |
| GUARDED_RELR_COVERAGE | INCONCLUSIVE | 已确认新增 1329 rootfs RELR；精确 Guard/重新链接分母 UNKNOWN |
| IMAGE_SIZE_OPTIMIZATION | INCONCLUSIVE | 下载包 +0.2584%；跨构建，不能纯归因 |
| ELF_SIZE_OPTIMIZATION | INCONCLUSIVE | rootfs ELF −16,295,600 B；跨构建，非单变量收益 |
| RELOCATION_VALIDATION | INCONCLUSIVE | 格式/重点独立解码通过；全镜像语义 NOT_VERIFIED |
| ABI_COMPATIBILITY | INCONCLUSIVE | 253 个 NEEDED 差异及其它待复核变化 |
| SECURITY_COMPATIBILITY | INCONCLUSIVE | 静态关键标志未发现回退，未验证实际安全功能 |
| BUILD_REGRESSION | INCONCLUSIVE | 发布成功，新增 warning/混合工具链需复核 |
| RUNTIME_MEMORY | NOT_TESTED | 本轮未连接设备 |
| RUNTIME_PERFORMANCE | NOT_TESTED | 本轮未连接设备 |
| FORMAL_NO_REGRESSION | NOT_TESTED | 不将静态或旧单库 pilot 转为产品级 PASS |

## 构建身份与 Baseline

[QuickBuild 1245047](https://quickbuild.tizen.org/build/1245047) 成功；开始 2026-12-01 09:03:53，结束 15:17:16（QB 显示值；产物日志明确 UTC）。ARMv7l 子构建 1245050 成功，headed 镜像子构建 1245472 成功（14:49:44，27m13s）。QuickBuild 页面快照、公开 build.xml、source manifest、MIC 配置/XML/KS/日志及下载记录在 raw/。

Candidate Unified=`20261201.090353`，输入 Profile reference=`20261127.023012`，Base=`20261201.012629`。参考 Base=`20261126.003222`。两个镜像的 1250 个 RPM 均从元数据完成匹配。源码 manifest 有 **51 个 Unified 项目、7 个 Base 项目 revision 不同**（source-manifest-differences.csv）。

LLVM Candidate VCS=`3bf2e511e562a4b434ebe0cfffc84fb694c897f5`，其直接 parent=`2c661e1c3976c8108987e05049af5cafd665a18d`。11/27 参考 LLVM 是 `61ef5d31ca91025c414c748477bef0c64ddfa67c`；中间还有 CLANG_DEFAULT_LINKER=lld 和 clang.cfg 的 -Wl,-z,nostart-stop-gc 修改。因此对比含 GNU ld→LLD 的变化，不是单一 RELR。具体日志也从 /usr/bin/ld 的探测诊断变成 ld.lld。

dali2-adaptor 两侧都叫 3.0.0-1，但源码从 a0542682cbdddccbe6f87874c17be0a17c505fa5 变成 d83b5df23341f62d9860d1fd5eff81c8a8f592d9；**版本号相同不代表内容相同**。glibc 两侧源码 d319f41b… 相同，但 RPM 2.40-1.12 → 2.40-1.15，loader/libc ELF hash 也不同。headed archive 不包含 RPi4 kernel boot image，不能由 glibc 或 kernel headers 版本推出实际内核；配套 boot-armv7l-rpi 下载链接已由 QB 提供，未作为本轮设备部署输入。

额外发现参考 .ks 的发布 SHA256 校验失败，详见 regressions.md；镜像归档本身及包/文件清单均匹配官方 checksum。KS/XML 差异保存为 image-config-*.diff，参考 KS 配置完整性不能标为 PASS。

LLVM RPM VCS、checksum 与公开仓库元数据相符。原 x86_64 lld SHA256 为 23db24f8ca0871ee34d7d504c5a7332262bc8f97f5f0f47576b7e685a94c92c1；GBS 安装的 clang-accel-x86_64-armv7l 提供 /emul/usr/bin/ld.lld，SHA256 为 5fda9c7051389efbd8ff084252b43e067d0e486a4971ed025a15cda1b28235c6。其 .text/.rodata 与原 x86_64 lld 完全相同，interpreter 改为 /emul/usr/lib64/ld-linux-x86-64.so.2；不能将二者整文件 hash 不同误判为不同链接实现。ARM /usr/bin/lld 的身份也保存在 toolchain/arm/identity.json。发布日志没有逐进程 execve hash，本轮未执行所下载的任何工具链/目标 ELF。

Guarded commit 的 Change-Id 为 Iabe5517aa670a851f824297a8ef89e9822731633；公开 Gerrit query 返回空列表，Gerrit 数字编号/评审状态 UNKNOWN，不以本地 commit trailer 冒充服务器评审证据。

## Guard 审核

真实 diff 已保存 raw/local-guarded-relr.patch，非仅按 QB 名称推断。触发时间在 markLive 之后，基于保留下来的 --as-needed 输入。

- 只允许 EM_ARM + ELF32LE + shared；不默认处理 PIE/ET_EXEC、-r、binary 输出。
- 排除 emit-relocs、CMSE implib、nmagic/omagic、rodynamic、notext、多 partition、section-start、FILTER/AUXILIARY、显式 linker script/default script/dynamic-linker/no-dynamic-linker，及脚本 SECTIONS/PHDRS/MEMORY 等特殊布局。
- 需要实际保留的 libc.so.6 输入，它的 DT_NEEDED 含 ld-linux.so.3，并有合法 GLIBC_ABI_DT_RELR verdef。这个条件检查链接输入，不证明目标设备任意 loader/rootfs 兼容。
- 任意显式 --pack-dyn-relocs、Android tag 选项、-z pack-relative-relocs 或 -z nopack-relative-relocs 都绕过默认策略。保留原 readConfigs 优先级：最后的 -z pack/nopack 决定该分支，若未启用 pack 分支则读取 --pack-dyn-relocs；所以 nopack 与 --pack-dyn-relocs=relr 合用仍可能显式产生 RELR，不能把 nopack 理解为覆盖所有选项的总开关。
- 只有实际存在 RELR 节时才补充版本需求；无 relative 数据的空目标不强加需求。GNU ld/gold 不受本 patch 控制。

## 尺寸与覆盖率

| Metric | 11/27 参考镜像 | Guarded RELR Candidate | Delta (B−A) | Change |
| --- | --- | --- | --- | --- |
| Downloaded Image Size | 575,507,177 | 576,994,220 | +1,487,043 | +0.2584% |
| Compressed Rootfs Size | 未单独发布 | 未单独发布 | N/A | N/A |
| Uncompressed rootfs.img Size | 1,342,586,880 | 1,325,830,144 | -16,756,736 | -1.2481% |
| Runtime-rootfs Total ELF Size | 645,844,424 | 629,548,824 | -16,295,600 | -2.5231% |
| Total installed RPM archive bytes (1250 packages) | 425,546,184 | 426,113,623 | +567,439 | +0.1333% |
| Runtime-rootfs Dynamic Relocation Size | 24,614,528 | 17,683,784 | -6,930,744 | -28.1571% |
| Runtime-rootfs RELR ELF Count | 0 | 1,329 | +1,329 | N/A |
| REL/RELA ARM Relative Count | 2,305,076 | 1,415,395 | -889,681 | -38.5966% |
| Decoded RELR Target Count | 0 | 888,353 | +888,353 | N/A |
| PT_LOAD file bytes (debug companions excluded) | 632,623,630 | 619,729,554 | -12,894,076 | -2.0382% |

| 全容器口径，含 initramfs 副本 | Reference | Candidate | Delta | Change |
| --- | --- | --- | --- | --- |
| all_ELF_copies | 2,997 | 2,997 | +0 | +0.0000% |
| all_ELF_bytes | 686,739,192 | 669,618,052 | -17,121,140 | -2.4931% |
| all_relocation_bytes | 25,831,600 | 18,817,984 | -7,013,616 | -27.1513% |
| all_RELR_copies | 0 | 1,373 | +1,373 | N/A |

Runtime-rootfs 全 ELF 覆盖率 = 1329/2838 = 46.83%；这包含两个非加载 debug 文件作为磁盘口径。Candidate 中按 ARM relative target 的未压缩 REL 表字节口径，压缩覆盖 888,353/(888,353+1,415,395) = **38.56%**。这不是所有动态重定位类型的覆盖率，也不是所有符合 Guard 的覆盖率。

两侧 runtime-rootfs 都是 2831 个 ET_DYN、7 个 ET_EXEC；ET_DYN 含 PIE，不能直接称为共享库数。排除两个 debug companion 后，按 ELF type/PT_INTERP 分类为 780 个 executable/PIE 和 2056 个 DSO-like 文件。字段与明细保存在 JSON，未推断无解释器文件一定可直接执行。

Candidate .relr.dyn 共 188,368 B，表达 888,353 个地址；若仅把同一组地址表示成 ELF32 REL 条目需 7,106,824 B，编码差 6,918,456 B。该值仅描述已产生表的表示空间，不包含新增 ABI 字符串、节头、对齐、RPM 或文件系统压缩，不能作为独立 ELF A/B 或 PSS 实测。

尚有 1497 个带普通 relative 的 ELF 没有 RELR。relr-coverage.csv 分开记录架构/PIE/直接 libc 等静态提示，最终链接 Guard eligibility 与 actual-relink 分母保持 UNKNOWN。源码/版本相同的配对仍受工具链和依赖混杂；共有 2047 个这样配对，不提升为受控试验。

已取得 2010 份（每侧 1005）包构建日志；457 个包可识别到链接命令外观。命令启发式沿用 Phase 1，探测与配置文本分开；隐藏 Ninja/CMake 命令不能填成实际 argv。ANGLE 有 4 条实际形态的 -fuse-ld=gold 链接命令；其它 GNU/default linker、预编译、缓存及 opt-out 分类按证据不足保留 UNKNOWN。本次日志检索未发现显式 pack/nopack/pack-dyn-relocs，含义是未发现证据，并非证明不存在。

## 内存与性能边界

按 4 KiB 页对每个 runtime ELF 的动态重定位元数据地址范围取并集，再跨文件求和：参考 8812 页、Candidate 7630 页。这是文件/虚拟布局指标，可能与其它节共页；不是驻留页或共享页实测。只读 PT_LOAD 的分段方式变化很大，不能按 R-only 段大小直接推系统 PSS。

RELR 压缩的是元数据，仍需写入原有 relocation target。Candidate targets 分布的 4 KiB 页数见逐 ELF JSON；不能把 metadata 压缩量当 Private Dirty 节省。旧 libgeocoding pilot 的 −31.22% latency/−35.62% 测试进程 PSS 不外推整机。

## 下一步和证据

先准备相同 51 项覆盖提交、相同 Base 依赖/宏/clang.cfg、相同 ARM headed 配方，仅 LLVM 从 guarded commit 退到 parent 2c661e1c… 的非 Guarded 镜像；本轮没有触发构建。固定 dali-adaptor 的完整 revision，不能只固定 3.0.0。修复/解释 ABI 差异后再经授权执行 device-validation-plan.md。

主要输出：baseline-elf-inventory.csv / candidate-elf-inventory.csv（runtime rootfs）、*-all-image-elf-inventory.csv（另含启动副本）、elf-ab-comparison.csv、relr-coverage.csv、boot-elf-inventory.csv、rpm-ab-comparison.csv、top30-improvements.md、focus-components.md、regressions.md、image-size-comparison.md。原始证据和 SHA-256 见 artifact-sha256.json；浏览器认证 profile 不作为交付证据，不输出 cookie/token。

复用 analysis/elf_audit.py、analysis/ext4_ro.py 与 Phase 2B/2D ELF 语义工具，只在本目录添加适配脚本；原报告、GBS 配置、实验产物、Gerrit 和设备均未修改。复现命令见 COMMANDS.md。本轮的 PASS 仅限明确证据收集/格式检查范围。
