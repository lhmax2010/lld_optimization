# TV Tizen LLVM/LLD 研发阶段汇报（定位修正版，2026-12-09）

## 中文

**研发定位：** TV Tizen 是最终产品目标。当前 TV 镜像尚未完成 LLD 适配，因此代码、RPM、镜像和真机优化验证使用 **Tizen headed RPi4**。TV 产品只帮助选取代表性组件；当前不要求 TV 私有源码、Kernel 配置或构建根。现选 RPi4 Dali3（代表 TV Dali2 UI 家族）、GStreamer、Chromium、CoreCLR 和 RPi4 Kernel。任何 RPi4 收益都不是 TV 产品收益。

**正式交付进度：** Guarded RELR 的独立 `tizen_base` 移植通过 2,557 项标准 LLD 测试；独立 ARM EHABI ICF 正确性修复通过 2,559 项标准测试。ThinLTO 默认关闭配置已准备评审。三项均未正式合入或获准产品默认启用。

**已量化结果：** RPi4 实验镜像 RELR 新增覆盖 1,329 个 ELF、配对 ELF 总大小 −6,783,840 B、重定位节 −6,918,456 B；压缩下载包 +117,941 B，且 Base 输入存在漂移。旧 Safe ICF RPi4 镜像 `.text` 合计 −2,613,884 B，但早于 EHABI 修复。已完成的 GStreamer 1.24.11 ThinLTO 包级 A/B 使用 409/409 匹配依赖，157 个 ELF 总和 −107,556 B、主 RPM +3,304 B，弱符号差异待 ABI 评审。HarfBuzz、RE2 等结果继续作为各自受控实验的有效证据。尚无 TV 产品实测优化收益。

**本轮输入收敛与下一步：** 已从匹配 Unified 仓库校验 Dali3 的 SRPM/spec，以及 RPi4 Kernel 的 `.config`、`zImage`、`Module.symvers`；Kernel Baseline 为 `CONFIG_LTO_NONE=y`，DCE 具备能力但未启用。实际 GBS/Kernel 最终 argv、工具链二进制哈希和可复用构建根仍需核实，尚无新增 Candidate 收益。复用既有 GStreamer A/B；按统一 Baseline、独立 Candidate 逐项验证，大编译迁移至获准高性能机器。Kernel 启动/模块、功能、安全、ABI/EHABI、性能和内存各设独立门槛。TV LLD 适配完成后另行进行版本映射与产品验收。

## English

**Positioning:** TV Tizen remains the target product. The present development and validation platform is **Tizen headed RPi4**, because the TV image has not yet completed LLD adaptation. TV installation evidence selects representative component families; private TV source/config is not a prerequisite for current RPi4 experiments. Dali3 represents the UI framework family used as Dali2 in TV, alongside GStreamer, Chromium, CoreCLR and the RPi4 Kernel. No RPi4 result is labeled a TV product gain.

**Formal readiness:** The independent Guarded RELR `tizen_base` port passed 2,557 standard LLD tests; the separate ARM EHABI ICF correctness change passed 2,559. Default-off ThinLTO platform configuration is prepared for owner review. None is formally merged or product-enabled.

**Measured scope:** In experimental RPi4 images, RELR covered 1,329 additional ELF and reduced paired ELF bytes by 6,783,840 and relocation bytes by 6,918,456; the compressed download grew 117,941 bytes with Base drift. The old Safe ICF image reduced aggregate `.text` by 2,613,884 bytes before the EHABI fix. A matched-dependency GStreamer ThinLTO component A/B reduced 157 paired ELF by 107,556 bytes while its main RPM grew 3,304 bytes and one weak export changed. Other controlled RPM studies remain valid in their original scope. TV product optimization benefit is not measured.

**Input progress and next work:** Matching Unified source RPM/spec for Dali3 and `.config`/`zImage`/`Module.symvers` for the RPi4 Kernel were checksum-verified. The Kernel Baseline uses `CONFIG_LTO_NONE=y`; dead-code elimination capability exists but is disabled. No new Candidate build or gain is claimed. Preserve the completed GStreamer pair, recover exact build argv/toolchain binary identities and dependency roots, then run one shared Baseline with isolated one-variable Candidates on an authorized high-performance machine. ABI, EHABI, Kernel boot/modules, security, function and real workload performance/memory are separate gates; TV integration follows a later LLD-adapted product image.
