# Generic Orderfile Core v1.1 Phase 1 P1 整改回执

> 后续定向复审发现发布回执仍可被重新重放认可，该项已按单独补丁处理。本文件保留初次整改的记录。 [最终定点整改](FINAL_P1_REMEDIATION.md)

复审基线为 `4d6ab732fe8376877713094831f7f2c95cbbe833`。四项 P1 均已整改并通过本轮回归，等待 Claude Code 针对性复审。Phase 2 保持 HOLD。

| 事项 | 整改及验收证据 |
| --- | --- |
| P1-1 Google 确定性 | 原双 TU 固定 Profile 用旧实现独立生成 24 次，得到 13 次与 11 次两种名单。修复后，三个真实输入各运行 BP 和 Google，每种组合独立运行 24 次，6 组各自只产生一种 native／Release 名单。另对三个真实 Google 输入及等长 Cluster 合成夹具分别改变实际生成器进程的 24 个 `PYTHONHASHSEED`，各自仅产生一种 native 名单。 |
| P1-2 Profile 来源 | 逐轮绑定采集、进程、场景、DSO Build ID、原始 SHA、trace index、序列 SHA 和 weight。indexed 输入必须与按规范采集顺序、长度及 reservoir 重新 merge 的字节一致。复制、重复进程及观察回执、交换 indexed 来源标签均被拒绝。两次真实进程采集到相同 profraw 字节仍可通过，因为观察回执独立。 |
| P1-3 Dependency Lock | generate、replay、verify 核验同一份锁。锁包含 Generic 实际模块、Validator、选中生成器及 vendor、证据核验依赖、实际工具和所有受管输入。替换模块、工具路径、同版本不同 SHA、修改已发布锁均被拒绝，恢复原依赖后 replay、verify 恢复通过。 |
| P1-4 逐身份排除 | 移除整类放行。FFmpeg 7 项均按实际 IRPGO 名、TU、DWARF inline origin／实例范围、ET_REL、Map 和最终 ELF 重新核验。复放删减 Training 局部符号导致的 5/6 场景，仍有可排序 Release 定义的身份被阻断。 |

[跨进程批次](evidence/remediation/DETERMINISM.json) · [旧版本非确定性](evidence/remediation/OLD_GOOGLE_REPRO.json) · [23 项新增检查](evidence/remediation/P1_REGRESSION.json) · [逐身份证明](evidence/remediation/LIVE_INLINE_PROOFS.json)

## 生成、绑定及功能结果

| 固定输入 | 精确匹配与已知代码字节 | 实际链接及功能 |
| --- | --- | --- |
| FFmpeg 8.0.1 x86_64 | 保留原始 205/212（96.70%）及 151195/152189 B（99.35%），7 项证实为 Release inline-only，另报 205/205 可排序覆盖 | BP、Google 的 native 和 Release 名单均保持历史字节一致。两种候选各有 205 项实际 LLD 放置，均用实际加载库通过 72 帧 I420 差分。 |
| 原双 TU DSO | BP、Google 均 6/6，192/192 B | 两种策略均实际重链接并对照三个输入，oracle 为 `19`、`36`、`46 34`。 |
| 改 DSO 名、源码及对象目录 | BP、Google 均 6/6，192/192 B | 两种策略均实际重链接并通过同一组三个 oracle。 |

Google 原版在为同长 Cluster 排序时，共有两个入口只比较长度。适配器在两处增加 Cluster 内符号序列字典序作为第二键，保留主排序目标、合并和距离更新逻辑。原双 TU 历史 Google 名单的 6 个位置随两个等长 Cluster 换位，集合不变，Release SHA 由 `689912c77b72…` 变为 `d46f7ea6803e…`。改名配置 Google、两组小型 DSO 的 BP、FFmpeg 两种策略和 frozen vendor 原件均与各自历史对照一致。生成回执记录实际 generator ID、vendor 和 Adapter SHA。

[FFmpeg 回执](evidence/remediation/FFMPEG_REGRESSION.json) · [双 TU 回执](evidence/remediation/DUAL_TU_REGRESSION.json) · [改目录回执](evidence/remediation/RENAMED_DUAL_TU_REGRESSION.json) · [经脱敏的依赖锁](evidence/remediation/DEPENDENCY_LOCK.json) · [公开生成／链接回执](evidence/remediation/REAL_PROFILE_AND_LINK_RECEIPTS.json)

## 来源边界与保留项

- FFmpeg 用冻结的原始 Profile、采集日志、Build ID 和 Release 闭包重放。历史进程实例信息按 `EXTERNAL_DECLARED` 记录，保留原日志与 profraw 的绑定，未补造进程启动时间。小型样例的 launcher 实际观察 PID 和进程启动标识，按 `COLLECTOR_OBSERVED` 记录。两次相同字节测试使用进程级 `setarch -R`。回执可信度依赖采集方，Profile 二进制本身无法证明场景或进程身份。
- 正向 Training-inline 绑定需真实 IRPGO 身份、具体 DWARF inline 实例和唯一 Release 定义。本轮保留的 FFmpeg Profile 未覆盖此分支，删减符号的负向场景已经验证。编译宏、生成头文件等更完整的构建来源仍由调用方提供。动态 ABI 及真实排序是重链接门禁，业务正确性由独立功能 oracle 验证。
- 原 15 项及新增 23 项检查全部通过。原 15 项包含 2 项单元测试与 13 项真实 DSO 集成检查。v0.1、v0.2、v0.3 和 Standalone v1.0 冻结回归通过。历史归档、冻结厂商代码和 FFmpeg 构建未修改。49→26 个 4 KiB 页和 8→2 个 64 KiB 页仍是历史链接实例的静态值，运行性能为 `NOT_MEASURED`。

[原集成检查](evidence/remediation/ORIGINAL_INTEGRATION_TESTS.json) · [中文指南](USER_GUIDE.md) · [Manifest 模板](MANIFEST.example.json)
