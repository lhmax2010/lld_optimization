# Phase 3.1 FFmpeg ARMv7l AutoFDO + CDSort

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

**验收建议 `PASS_WITH_OPEN_ISSUES`。** G0、单变量配对、真实布局变化、体积和静态 ABI 门禁均通过。FFmpeg 8.0.1 `libavcodec.so.62` 的 87 条有效边，加权中点距离从 **150,991.75 B 降至 33,781.35 B（−77.63%）**。固定热点代码的 4 KiB/64 KiB 页数分别从 **31/6 降至 26/3**。整个可执行段的页覆盖保持 826/53。启动时间、CPU、驻留和缺页收益仍为 `UNKNOWN`。 [对照数据](FFMPEG_CDSORT_COMPARISON.tsv) · [图与布局归因](CGPROFILE_EFFECTIVENESS.md)

## G0 和单变量设计

| 冻结项 | 已核对证据 |
|---|---|
| 源码和 Profile | M1 既有先导实验 AFDO 保留根，FFmpeg 源码 revision `5fe76358596f66e955f005094e6f34ca525ab23d`。目标为 ARMv7l Thumb-2、softfp。真实编译配置含 `-ffunction-sections` 和 `-fprofile-sample-use`。SOURCES 中 extbinary、生成锁、实际消费回执三方 SHA256 均为 `bab0130ccf4b72952092cfbdcd0c19b820bb2e85cb7843d9ecff667225be8485`。历史 libavcodec 有 1,959 条正数 AppliedSamples。 [输入锁](evidence/g0/link-input-lock.json) |
| 完整链接输入 | 保留 Makefile/config 的单目标 dry run 恢复 363 个有序 FFmpeg 对象。四个 CRT 对象由固定 Clang 22.1.8 cross-driver `-###` 展开。367 个直接对象均为原生 ARM ELF32 ET_REL。363 个 FFmpeg 对象逐个与留存构建树比对 SHA256。版本脚本、libavutil DSO、系统库、归档及脚本收据一并冻结。六次实际 LLD 依赖清单各 379 个唯一文件路径，ordered trace 确认两组各拉入同样的 12 个 `libgcc.a` 成员。 [Make dry run](../../PUBLIC_ARCHIVE.md) · [Clang 预演](../../PUBLIC_ARCHIVE.md) · [实际依赖](../../PUBLIC_ARCHIVE.md) · [归档成员](evidence/audit/archive-members.json) |
| 链接器和选项 | Tizen LLD 22.1.8，SHA256 `8b078d75bfd4a07f8e713ccd714b90091690393b7d2f5183f2a5f1ae49e19a65`。固定 Native、ICF/GC/RELR/BP 关闭、无显式排序名单和文本图、同样的依赖/Map/诊断开关。原构建外层曾导出 `LDFLAGS`，留存 `config.mak` 和 dry run 读到的实际目标配方没有 GC。ARM LLD 默认最大页为 64 KiB，本对照两边显式选 4 KiB，以保持历史 DSO 的 PT_LOAD 对齐。 [历史日志](../../PUBLIC_ARCHIVE.md) · [R-A1 argv](evidence/g0/R-A1.argv.json) · [R-A2 argv](evidence/g0/R-A2.argv.json) |
| 资源和体积门禁 | 预算固定为 CPU 0、单 linker thread、每次最多 30 s、1 GiB Peak RSS、零编译、最多六次链接。门禁要求 `.text`、thunk 数和字节均无增长，新增 thunk 类型须归因，ABI 检查无未解释差异。实际共享同一 cwd、同一输出槽，展开的 LLD argv 只在最后一项出现 `none`→`cdsort`。 [预先冻结门禁](evidence/g0/experiment.json) · [G0 哈希](evidence/g0/freeze.sha256) |

历史日志保留的是简写 `LD`。本次完整 argv 来源是保留配方和 pinned driver 的还原，生产历史 linker 和历史完整 argv 保持 `UNKNOWN`。本次比较的两个 ELF 都用同一 LLD，这个结论不依赖旧 DSO 与 R-A1 的字节一致性。

## 验收结果

| 指标 | R-A1 OFF | R-A2 CDSort | 判定 |
|---|---:|---:|---|
| 加权调用距离，中点模型 B | 150,991.75 | 33,781.35 | −77.63%，最终 Map 的 endpoint 顺序发生变化 |
| 静态热点范围 4 KiB / 64 KiB VA 与文件页 | 31 / 6 | 26 / 3 | 固定 16 个输入节，93,442 B |
| 所有有效端点 4 KiB / 64 KiB VA 与文件页 | 74 / 9 | 46 / 4 | 固定 94 个输入节，184,022 B |
| 全 executable PT_LOAD 页 4 KiB / 64 KiB | 826 / 53 | 826 / 53 | 静态可执行段范围 |
| `.text` / 内部 padding，B | 3,372,792 / 1,098 | 3,372,792 / 1,098 | 通过 |
| Thunk 数 / B | 22 / 264 | 22 / 264 | 同一批 interworking 目标，门禁通过 |
| `.ARM.exidx` / ELF，B | 10,872 / 23,422,660 | 10,968 / 23,422,724 | +96 / +64；按输入代码节核对 unwind 描述一致 |
| 链接 wall 中位 ms / 最大 Peak RSS KiB | 70.957 / 141,332 | 72.966 / 141,640 | +2.009 ms / +308 KiB。三次测量描述主机开销 |

配对按 `OFF, ON, ON, OFF, OFF, ON` 进行。同组 3 次 ELF、Map、stdout、stderr、依赖文件哈希一致；两组 stderr 均为空。Validator v0 源码哈希与冻结版本一致，两个 manifest 各运行两次，每组五个报告文件逐字节一致。ABI 静态核对 145 条 dynsym 定义、288 条 UND、版本、NEEDED/SONAME、GNU_RELRO、非执行栈和动态重定位类型及数量。实际加载、解码和真机正确性等待后续执行。 [重复链接](evidence/links/completion.json) · [ABI 回执](evidence/audit/abi-contract-match.json) · [Thunk 与大小](THUNK_AND_SIZE_ANALYSIS.md)

## 归档与下一阶段

公开副本包含配对脚本、argv、输入清单、原始哈希及布局分析。原始 ELF、完整 Map 和 profile 由受控档案保存。获取同一输入须经授权并核验 SHA256。 [配对脚本](evidence/run_pair.py) · [输入清单](evidence/g0/link-input-lock.json) · [重复链接回执](evidence/links/completion.json)

**下一阶段建议 `CONDITIONAL GO`，限另行审批的 FFmpeg L3。** 先冻结匹配的部署包、板卡授权、启动到首个正确解码帧的 oracle、历史训练场景及独立 held-out 输入。用当前 LLD OFF 作为可回退基线。先通过加载和功能验证，再量化启动、CPU、RSS/PSS、缺页及稳态。Phase 3.1 只执行六次主机重链接和离线审计，Temporal Runtime 维持原有待批状态。 [Phase 3 门禁](../phase2/PHASE3_EXECUTION_PLAN.md)
