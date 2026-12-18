# G-9 nnstreamer TFLite filter 导出裁剪

## 1. 冻结输入 — PASS

Unified `20261214.135307` 的 build.xml 指向 Base `20261214.053108`。按 G-8 ARMv7l 求解结果冻结 **345** 个依赖，**290** 个按 SHA 复用，**55** 个从这对公开快照补下载。依赖 NVR 与发布构建日志 **345/345** 相同，离线重建本地仓库元数据后求解保留同一套 345 个 RPM 身份。包和原始项目配置均通过 SHA-256 校验。

基准对照包括同源的 **29** 个已发布 ARMv7l/noarch RPM，其中 21 个此次补下载，8 个按 SHA 复用。原始 SRPM 为 `nnstreamer-2.7.0-0.src.rpm`，VCS 为 `52db30a309878353f0282a2d781e82ebcb619f00`。发布日志记录 Clang/LLD 22.1.8 和 `ninja -C build -j8`，隔离构建两边沿用八个 Ninja jobs 和单包调度。

[依赖 URL 与校验](frozen-inputs.csv) · [发布 RPM URL 与校验](published-rpms.csv) · [输入摘要](freeze-summary.json) · [公开构建日志身份](publication-log.csv)
