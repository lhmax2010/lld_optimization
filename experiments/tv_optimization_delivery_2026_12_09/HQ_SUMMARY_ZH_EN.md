# TV Tizen LLVM/LLD 研发阶段汇报（定位修正版，2026-12-09）

## 中文

**研发定位：** TV Tizen 是最终产品目标。当前 TV 镜像尚未完成 LLD 适配，因此代码、RPM、镜像和真机优化验证使用 **Tizen headed RPi4**。TV 产品只帮助选取代表性组件；当前不要求 TV 私有源码、Kernel 配置或构建根。现选 RPi4 Dali3（代表 TV Dali2 UI 家族）、GStreamer、Chromium、CoreCLR 和 RPi4 Kernel。任何 RPi4 收益都不是 TV 产品收益。

**正式交付进度：** Guarded RELR 的独立 `tizen_base` 移植通过 2,557 项标准 LLD 测试；独立 ARM EHABI ICF 正确性修复通过 2,559 项标准测试。ThinLTO 默认关闭配置已准备评审。三项均未正式合入或获准产品默认启用。

**已量化结果：** RPi4 实验镜像 RELR 新增覆盖 1,329 个 ELF、配对 ELF 总大小 −6,783,840 B、重定位节 −6,918,456 B；压缩下载包 +117,941 B，且 Base 输入存在漂移。旧 Safe ICF RPi4 镜像 `.text` 合计 −2,613,884 B，但早于 EHABI 修复。已完成的 GStreamer 1.24.11 ThinLTO 包级 A/B 使用 409/409 匹配依赖，157 个 ELF 总和 −107,556 B、主 RPM +3,304 B，弱符号差异待 ABI 评审。HarfBuzz、RE2 等结果继续作为各自受控实验的有效证据。尚无 TV 产品实测优化收益。

**代表性组件新进展：** Dali3 的 ThinLTO backend 已在 454 项编译输入及 LLD 链接中证实；核心 ELF −170,408 B，主 RPM +31,088 B。新增消费者复核将 326 个消失的弱导出归为 311 个函数、15 个对象；本包内直接消费者为 0，外部插件/SDK 仍未知，严格 ABI 不通过。Machine Outliner 在样本中产生 180 个 helper；核心 ELF −25,248 B、主 RPM +16,820 B，EHABI 语义和性能未验证。 新增 GStreamer 1.24.11 独立包级 A/B：157 个 ELF 合计 −287,216 B（−2.07%），主 RPM +18,020 B（+2.24%），13 个运行 RPM +125,692 B；静态 ABI/安全及隔离 QEMU 基础功能通过，EHABI 语义与真机性能未测。包级轻量化推广 NO-GO。真实 Dali3 bitcode 的 GFM 对象级分配节反增 10,760 B，暂不扩大构建。已有 `-Oz` 结果只作历史存档，**不列为重点成果或后续任务**。这些都是 RPi4 包/对象静态结果，不是 TV、PSS 或性能收益。

**下一步：** ThinLTO 默认关闭平台配置进入 owner 评审，包级弱导出、`libgcc_s`/版本依赖、公开静态归档和 opt-out 继续作为硬门槛。RPi4 Kernel DCE 的内网执行 Guide 已提交，实际 Baseline/DCE 构建、模块/KMI 与启动均 NOT_TESTED；Kernel ThinLTO 仍受 ARM32 Kconfig 阻断。GStreamer 硬件除法由真实对象扩展到 Core DSO 受控重链：未剥离 ELF −1,640 B、`.text` −744 B，但 RPM 和运行性能未测，且一台 RPi4 的 `idivt` 证据不代表全产品 CPU 范围。RELR 与 EHABI ICF 的独立正式评审材料已整理，尚未提交或合入。TV LLD 适配完成后另行进行产品验收。

## English

**Positioning:** TV Tizen remains the target product. The present development and validation platform is **Tizen headed RPi4**, because the TV image has not yet completed LLD adaptation. TV installation evidence selects representative component families; private TV source/config is not a prerequisite for current RPi4 experiments. Dali3 represents the UI framework family used as Dali2 in TV, alongside GStreamer, Chromium, CoreCLR and the RPi4 Kernel. No RPi4 result is labeled a TV product gain.

**Formal readiness:** The independent Guarded RELR `tizen_base` port passed 2,557 standard LLD tests; the separate ARM EHABI ICF correctness change passed 2,559. Default-off ThinLTO platform configuration is prepared for owner review. None is formally merged or product-enabled.

**Measured scope:** In experimental RPi4 images, RELR covered 1,329 additional ELF and reduced paired ELF bytes by 6,783,840 and relocation bytes by 6,918,456; the compressed download grew 117,941 bytes with Base drift. The old Safe ICF image reduced aggregate `.text` by 2,613,884 bytes before the EHABI fix. A matched-dependency GStreamer ThinLTO component A/B reduced 157 paired ELF by 107,556 bytes while its main RPM grew 3,304 bytes and one weak export changed. Other controlled RPM studies remain valid in their original scope. TV product optimization benefit is not measured.

**Representative-component progress:** Dali3 ThinLTO backend is proven across 454 compiles and the LLD link; core ELF fell 170,408 bytes while main RPM grew 31,088 bytes. A saved-artifact consumer audit classified 326 lost weak exports as 311 functions and 15 objects; none is directly imported within the package, while external plugin/SDK consumers remain unknown. Strict ABI is unresolved. Machine Outliner produced 180 helpers in a sample; core ELF fell 25,248 bytes and main RPM grew 16,820 bytes, with EHABI semantics and performance untested. A new independent GStreamer 1.24.11 package A/B reduced 157 ELF by 287,216 bytes (2.07%) while the main RPM grew 18,020 bytes (2.24%) and 13 runtime RPMs grew 125,692 bytes; static ABI/security and isolated QEMU basic function passed, while EHABI semantics and real ARM performance remain unknown. Package-wide size enablement is NO-GO. A real Dali3 GFM bitcode object grew 10,760 allocated bytes, so expansion is stopped. Prior `-Oz` data is archived only, outside Friday priority and future tasks. These are RPi4 package/object static results, not TV, PSS or CPU gains.

**Next work:** The default-off ThinLTO configuration goes to owner review, with weak exports, `libgcc_s`/version dependencies, public native archives and package opt-outs as hard gates. An executable RPi4 Kernel DCE internal build guide is submitted; actual build, module/KMI and boot remain NOT_TESTED. ARM32 Kernel ThinLTO remains Kconfig-blocked. A controlled GStreamer Core hardware-divide re-link reduced the unstripped ELF by 1,640 bytes and `.text` by 744 bytes, but RPM and runtime performance remain untested; `idivt` on one recorded RPi4 does not establish a fleet CPU contract. Separate Guarded RELR and ARM EHABI ICF review materials are organized but not submitted or merged. TV acceptance follows a later LLD-adapted product image.
