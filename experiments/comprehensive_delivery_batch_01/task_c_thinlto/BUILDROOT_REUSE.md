# 匹配 GStreamer 包级 GBS 环境复用说明

- 官方源：`gstreamer-1.24.11-42.src.rpm`，SHA-256 `883b66c63534fd4861af215df921c7526ccda669f091c7e3b480259bfb74c16a`；spec VCS `platform/upstream/gstreamer#246a202e6f1d71395e39801862b2784c87965c5a`。
- Base 仓库：`tizen-base-toolchain_20261203.022926/repos/standard/packages/`；Unified 仓库：`tizen-unified-toolchain_20261203.094314/repos/standard/packages/`。完整 URL 在 `../../thinlto_gstreamer_product/gbs-matched.conf`。
- 私有 GBS root：`../../thinlto_gstreamer_product/GBS-ROOT/`；Candidate root：`../../thinlto_gstreamer_product/candidate-GBS-ROOT/`。两侧固定 409/409 官方构建依赖 NEVR；原 `gbs_lld.conf` 未修改。缓存随独立实验目录保留。
- 构建调用和用户/挂载/PID 隔离见 `../../thinlto_gstreamer_product/scripts/`、两侧 `logs/*-build.log.gz` 与 `logs/*-execve.log.gz`。原始 spec 保留；Candidate 仅 `-Db_lto=true -Db_lto_mode=thin -Db_lto_threads=1`。串行 GBS/编译设置已记录，资源/哈希见原报告。
- 实际 x86 加速器 Clang 22.1.8-3.1 SHA-256 `a4503090eb8ae65bf9a26778cfb38d962b2ce719c79ed5385a888940835cf92a`，LLD SHA-256 `16ca0f9ba691a4cd96e61bed60b3655dad146293b89a58778b61a6f58bf8309d`。使用它们前复核实际文件和包输入。

这是一份**GStreamer 所需闭包**，不是 HarfBuzz/RE2/EFL 的完整构建根。其他候选需分别核对源版本、BuildRequires 与官方 buildlog、源/依赖哈希；只补缺少的包，不把本根的 409 个依赖默认视为任何其他包的匹配环境。不在 QB、宿主或设备上直接重用可写 root。
