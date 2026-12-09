# TV Tizen LLVM/LLD 研发阶段汇报（定位修正版，2026-12-09）

## 中文

**研发定位：** TV Tizen 是最终产品目标。当前 TV 镜像尚未完成 LLD 适配，因此代码、RPM、镜像和真机优化验证使用 **Tizen headed RPi4**。TV 产品只帮助选取代表性组件；当前不要求 TV 私有源码、Kernel 配置或构建根。现选 RPi4 Dali3（代表 TV Dali2 UI 家族）、GStreamer、Chromium、CoreCLR 和 RPi4 Kernel。任何 RPi4 收益都不是 TV 产品收益。

**正式交付进度：** Guarded RELR 的独立 `tizen_base` 移植通过 2,557 项标准 LLD 测试；独立 ARM EHABI ICF 正确性修复通过 2,559 项标准测试。ThinLTO 默认关闭配置已准备评审。三项均未正式合入或获准产品默认启用。

**已量化结果：** RPi4 实验镜像 RELR 新增覆盖 1,329 个 ELF、配对 ELF 总大小 −6,783,840 B、重定位节 −6,918,456 B；压缩下载包 +117,941 B，且 Base 输入存在漂移。旧 Safe ICF RPi4 镜像 `.text` 合计 −2,613,884 B，但早于 EHABI 修复。已完成的 GStreamer 1.24.11 ThinLTO 包级 A/B 使用 409/409 匹配依赖，157 个 ELF 总和 −107,556 B、主 RPM +3,304 B，弱符号差异待 ABI 评审。HarfBuzz、RE2 等结果继续作为各自受控实验的有效证据。尚无 TV 产品实测优化收益。

**新增 Dali3 RPM 量化：** 已固定同一官方源码、459 项依赖和 Clang/LLD 二进制，并实际完成三个独立 Candidate。C++ `-Oz` 使核心 ELF −221,940 B、主 RPM −101,480 B；但弱导出、版本依赖及 EHABI 变化需复核。ThinLTO backend 已在 454 项编译输入及 LLD 链接中证实；核心 ELF −170,408 B，主 RPM +31,088 B，326 个弱导出消失，严格 ABI 未通过。Machine Outliner 样本出现 180 个 helper；核心 ELF −25,248 B，主 RPM +16,820 B，动态 ABI 保持但异常语义和性能未验证。以上均是 RPi4 匹配仓库的包级静态结果，**不是 TV 收益，也不是 PSS/性能结果**。仅保留针对性继续验证，不全局启用。

**下一步：** GStreamer 硬件除法真实对象实验保留 −118 B 代码节与 39→0 helper 重定位，但目标 CPU/ISA 兼容性未关闭。RPi4 Kernel 的 `.config`、`zImage`、`Module.symvers` 已校验；Kernel ThinLTO 在该 ARM32 Kconfig 下 BLOCKED，DCE/Size 的实际构建交给具备资源的内网机器，结果仍 NOT_TESTED。RELR 与 EHABI ICF 正式分支回归成果保留，尚未正式合入。Dali 的 ABI、EHABI、功能、性能和内存各设独立门槛；TV LLD 适配完成后另行进行版本映射与产品验收。

## English

**Positioning:** TV Tizen remains the target product. The present development and validation platform is **Tizen headed RPi4**, because the TV image has not yet completed LLD adaptation. TV installation evidence selects representative component families; private TV source/config is not a prerequisite for current RPi4 experiments. Dali3 represents the UI framework family used as Dali2 in TV, alongside GStreamer, Chromium, CoreCLR and the RPi4 Kernel. No RPi4 result is labeled a TV product gain.

**Formal readiness:** The independent Guarded RELR `tizen_base` port passed 2,557 standard LLD tests; the separate ARM EHABI ICF correctness change passed 2,559. Default-off ThinLTO platform configuration is prepared for owner review. None is formally merged or product-enabled.

**Measured scope:** In experimental RPi4 images, RELR covered 1,329 additional ELF and reduced paired ELF bytes by 6,783,840 and relocation bytes by 6,918,456; the compressed download grew 117,941 bytes with Base drift. The old Safe ICF image reduced aggregate `.text` by 2,613,884 bytes before the EHABI fix. A matched-dependency GStreamer ThinLTO component A/B reduced 157 paired ELF by 107,556 bytes while its main RPM grew 3,304 bytes and one weak export changed. Other controlled RPM studies remain valid in their original scope. TV product optimization benefit is not measured.

**New Dali3 component measurements:** Three independent RPM Candidates reused the same official source, 459 dependencies and Clang/LLD binaries. C++ `-Oz` reduced the core ELF by 221,940 bytes and main RPM by 101,480 bytes, with weak-export/version and EHABI changes requiring review. Verified ThinLTO bitcode and LLD backend reduced the core ELF by 170,408 bytes, but increased the main RPM by 31,088 bytes and removed 326 weak exports; strict ABI failed. Machine Outliner produced 180 helpers in a sample object; core ELF fell 25,248 bytes while main RPM rose 16,820 bytes. Dynamic ABI remained stable, but exception semantics and runtime performance were not tested. These are controlled **RPi4 package** file measurements, not TV, PSS or CPU gains. No candidate is approved for broad enablement.

**Next work:** Retain the real GStreamer hardware-divide object result (118-byte code reduction and 39→0 helper relocations) with its unresolved CPU/ISA compatibility gate. The matched RPi4 Kernel inputs are fixed; ARM32 ThinLTO remains Kconfig-blocked and actual DCE/Size builds belong on a resourced internal machine, with results NOT_TESTED. Retain separate Guarded RELR and ARM EHABI ICF formal-regression evidence; neither is merged. Dali ABI, EHABI, functional, workload performance and memory are separate gates. TV integration follows a later LLD-adapted product image.
