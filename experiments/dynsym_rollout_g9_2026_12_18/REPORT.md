# G-9 nnstreamer TFLite filter 导出裁剪

## 1. 冻结输入 — PASS

Unified `20261214.135307` 的 build.xml 指向 Base `20261214.053108`。按 G-8 ARMv7l 求解结果冻结 **345** 个依赖，**290** 个按 SHA 复用，**55** 个从这对公开快照补下载。依赖 NVR 与发布构建日志 **345/345** 相同，离线重建本地仓库元数据后求解保留同一套 345 个 RPM 身份。包和原始项目配置均通过 SHA-256 校验。

基准对照包括同源的 **29** 个已发布 ARMv7l/noarch RPM，其中 21 个此次补下载，8 个按 SHA 复用。原始 SRPM 为 `nnstreamer-2.7.0-0.src.rpm`，VCS 为 `52db30a309878353f0282a2d781e82ebcb619f00`。发布日志记录 Clang/LLD 22.1.8 和 `ninja -C build -j8`，隔离构建两边沿用八个 Ninja jobs 和单包调度。

[依赖 URL 与校验](frozen-inputs.csv) · [发布 RPM URL 与校验](published-rpms.csv) · [输入摘要](freeze-summary.json) · [公开构建日志身份](publication-log.csv)

## 2. 原版 Baseline — PASS

首轮隔离入口在 %build 前发现 GBS 的本地源码落点不存在。按 G-6 的已验证入口，在新的隔离根预置与原始 SRPM 一致的三个文件，进行一次环境重试。实际 %build 执行一次，GBS 退出 0。

本地构建与公开快照的 **29/29 非调试 RPM** 包名集合一致，**104/104 ELF** 逐字节一致，覆盖测试 RPM 的 ELF。filter 最终链接各有一次 target `/usr/bin/ld.lld` 和 accelerator `/emul//usr/bin/lld` execve。Meson 识别 Clang/LLD 22.1.8。目标 LLD SHA 为 `f31dd87b1262de96c418cb6cbfb1459279312d59afd79c25af454224044b4342`，加速 LLD SHA 为 `95c7d1dad5a48978671416e329a63ba3140a40818f8cfa30394319c0667d2792`。目标与加速 Clang 的哈希也已记录。

[ELF 对照](baseline-elf.csv) · [工具链与构建摘要](baseline-summary.json)
