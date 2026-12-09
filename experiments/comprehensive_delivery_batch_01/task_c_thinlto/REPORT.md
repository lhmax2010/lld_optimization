# Task C — ThinLTO 默认关闭平台机制评审包

**结论：默认关闭机制的配置补丁已在当前 `scm/meta/qb` master 独立工作树中干净应用，具备送配置 owner 评审的本地条件；实验 Unified ARMv7l QB 与产品启用均 BLOCKED。** 未提交 QB/Gerrit、未启动 QuickBuild、未连接设备。

## 当前源码与复用验证

2026-12-08 只读获取 `scm/meta/qb` master HEAD `17ee556f21f4eaa86b5c4917e95b7dd03d4e1d47`。Base `project_config` SHA-256 `fe00ccfb48579b473a9995d6d83682700b6b750029ac4bcb31cd26d9190ffc35`，Unified SHA-256 `a5abe9c7a6dcf2909799e6bbc6cca6349c2fe94d9cf74132db74eebc30f34086`，与先前 16 组宏展开所用配置内容完全相同。`base-default-off.patch` 和 `unified-armv7l-experiment.patch` 均可对该 HEAD `git apply --check`；仅前者已应用在本目录独立 `qb-source/` 工作树，未提交。

先前 [平台报告](../../thinlto_platform_adaptation/REPORT.md)、[本地准入](../../thinlto_platform_adaptation/local_admission/REPORT.md)和[完成记录](../../thinlto_platform_adaptation/completion/REPORT.md)直接复用：16/16 宏展开、Clang/GCC 隔离、编译与链接同步注入、`-fno-lto` 保留、`NM=llvm-nm` 条件导出、Meson libdrm 小型验证与 QB 分析器本地测试均已有记录。本轮进一步确认 Unified 实验补丁也可在已应用 Base 支持补丁的独立树上 `git apply --check`，但未实际应用实验开关。本轮未重跑三包 A/B 或重新生成 52 份潜在 opt-out。**宏关闭时参数字符串不变有证据；并未证明所有 RPM 逐字节不变。**

## 提交评审的两个独立变更

| 单元 | 文件 | 行为 | 当前状态 |
|---|---|---|---|
| Base 支持层 | `base-default-off.patch` | `_with_thinlto` 未定义时不注入 ThinLTO；活动 Clang 路径按 `_lto_disable` 和既有 `_lto_cflags` 判断；编译与链接同加 `-flto=thin`，链接 `--thinlto-jobs=1`；有条件导出 `NM=llvm-nm`。GCC 路径保持原样。 | 本地 apply/check 通过，**待配置 owner 评审** |
| Unified 实验开关 | `unified-armv7l-experiment.patch` | 仅 ARMv7l Unified 实验项目定义 `_with_thinlto 1`，删除该 hunk 可回滚。 | 草案；**不随默认关闭机制自动启用** |

`scm/meta/qb` 当前没有经验证的按源码包名自动覆盖 `_lto_disable` 的 project_config 机制；全局定义 `_lto_disable 0` 仍会抑制本宏路径。故实验开关前须按实际 QB 重建集合，在源码 spec 或经 owner 证明的包级元数据中实施 opt-out。`OPT_OUT_CONFIG.reviewed.csv` 包含 56 个来源固定的潜在行，四个现有 spec 补丁可复用；余下 52 行**不因清单存在而视为已经生效**。没有提前生成它们。

## GStreamer 新证据及 ABI 风险

[GStreamer 1.24.11 A/B](../../thinlto_gstreamer_product/REPORT.md)在官方 Unified `20261203.094314` / Base `20261203.022926` 仓库、409/409 依赖 NEVR 匹配的隔离 GBS 根上成功；两侧各 32 RPM，157 ELF 合计 −107,556 B、`.text` −109,360 B，但主 RPM +3,304 B、13 个运行时 RPM 合计 −188 B。实际 Clang/LLD 22.1.8、bitcode、combined index 与 native backend 证据已保存；QEMU 基础管线通过。核心库 ELF +6,796 B，真实 ARM 性能/内存 NOT_TESTED。`libgstcuda` 有一个弱动态导出消失，**严格 ABI 未通过**。详见 `ABI_RISK_LEDGER.md`。

在已保存的 157 个本包 ELF 中，没有对该弱符号的导入；Baseline 1247737 镜像的既有 2,838 项 DT_NEEDED 索引中，没有对 `libgstcuda-1.0.so.0` 的直接依赖，且该 DSO 确实安装于 `gst-plugins-bad`。这只能排除所列静态直接绑定，不能排除 `dlopen`/`dlsym`、外部 SDK 消费者或插件内部契约。提交 GStreamer owner 审查符号公开性、实际消费者、插件/视频功能及保留方式，不能自行宣布 ABI PASS。

## 四个交付层次与门禁

1. **默认关闭机制送审**：本地准备完成，配置 owner 决定正式 review；未合入。
2. **平台构建兼容性 QB**：先冻结实际重建包与 opt-out、确认 worker 有效宏/Clang/LLD 哈希、公开 `.a`/`.o` 仍为 native、构建失败及资源门禁；当前 BLOCKED。
3. **镜像优化 QB**：必须在平台构建兼容性过关后使用匹配 LLD-only Baseline，逐包确认 backend/ABI/功能/体积；当前 NOT_STARTED。
4. **正式产品启用**：真实设备业务性能、内存、异常、安全、SDK ABI 与回滚签署；当前 NOT_APPROVED。

`BUILDROOT_REUSE.md` 给出 GStreamer 已恢复的**包级**官方快照环境，不表示整个平台依赖已恢复。HarfBuzz 后续真机任务保持，未触碰设备。当前只建议提交默认关闭支持层评审，不建议启动全项目 ThinLTO 或把 GStreamer 的静态小幅 ELF 减少记为产品收益。
