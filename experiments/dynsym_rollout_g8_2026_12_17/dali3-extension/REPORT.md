# dali3-extension 3.0.0-1

**NOT_BUILD。** Web Engine Chromium 插件查找闭包 PASS，有 **1 个叶子**、**61,415 B** ELF 元数据代理值。公开依赖可解析、spec 可做单目标注入；现有源码包没有可用于该插件的无设备功能入口。[估算](estimate.csv) · [依赖图](graph.csv)

## 查找闭包和依赖图

在 dali-adaptor 的整个源码树查找动态调用。 `dali/internal/web-engine/common/web-engine-impl.cpp:57–71,110–134,155–195` 按默认、Chromium、LWE 或配置值拼出文件名，以 `RTLD_LAZY` 加载。镜像 `libdali3-web-engine-plugin.so` 与 Dali2 兼容名都通过符号链接指向 `libdali3-web-engine-chromium-plugin.so.0.0.0`；四个固定名字在发布 ELF 中均为全局定义。

| DSO | 拥有加载路径的源码 | 固定查找名字 | 范围 |
|---|---|---|---|
| Chromium Web Engine | `web-engine-impl.cpp` | `CreateWebEnginePlugin`、`DestroyWebEnginePlugin`、`GetWebEngineContext`、`GetWebEngineCookieManager` | 唯一叶子 |
| Camera player | `camera-player-impl.cpp:81–107` | `CreateCameraPlayerPlugin`、`DestroyCameraPlayerPlugin` | 对照 |
| Video player | `video-player-impl.cpp:81–147` | `CreateVideoPlayerPlugin`、`CreateVideoPlayerPluginBySource`、`DestroyVideoPlayerPlugin` | 对照 |
| Key extension | `key-impl.cpp:246–275` | `CreateKeyExtensionPlugin`、`DestroyKeyExtensionPlugin` | 对照 |
| Vector animation renderer | `vector-animation-renderer-plugin-proxy.cpp:88–98` | `CreateVectorAnimationRendererPlugin` | 对照 |

Web Engine 插件在镜像内没有 `DT_NEEDED` 进入边，源树中的显式 `RTLD_GLOBAL` 路径涉及其他模块。其直接提供者包含 `libdali3-adaptor.so.3`、`libdali3-core.so.3`、`libchromium-ewk.so` 和 EFL/Wayland 相关库。 `build/tizen/dali-extension.pc.in:10` 的 `Libs` 只提供库搜索路径；Web Engine 接口由 Dali adaptor 调用，四个 C 导出全部保留。构建期消费者仍需在实际 Baseline argv 上核对。[整树调用点](lookup-sites.csv)

## 注入、Baseline 和功能

- Tizen 的实际配方为 Autotools + libtool。 `dali-extension.spec:457–539` 设置公共 LDFLAGS，调用 `%configure` 后执行 make。 `build/tizen/web-engine-chromium/Makefile.am:25,54–75` 单列 `libdali3-web-engine-chromium-plugin.la` 及其 `libdali3_web_engine_chromium_plugin_la_LDFLAGS`。可只改 spec，在配置完成后向该目录生成的 Makefile 追加该目标的 LDFLAGS，限定一次命中；保留原公共和目标 LDFLAGS 的顺序。若未来进入 A/B，须检查 libtool 初链与可能的安装重链都只触及本目标。
- Unified `20261214.135307` / Base `20261214.053108` **5/5** DSO 的 RPM NEVR 与 VCS 对齐，依赖求解 **479** 项，缺失 **0**。目标已发布 RPM 的 ELF SHA 为 `747c31aa01a88c62b026b851cc96f50a45ff505ad805c5fc12264fc66c9f601c`，与镜像逐字节一致。镜像 `DT_NEEDED` 指向 `libchromium-ewk.so`、Elementary 和 Ecore Wayland，说明该发布产物使用 ECore 路径。正式 Baseline 的工具链路径和 SHA 待实际 execve 核实。[快照对齐](snapshot-matches.csv) · [公开输入](public-inputs.csv)
- **功能 NOT_AVAILABLE**。包内找到的 WebEngine plugin test 位于 `build/ubuntu/web-engine-lwe/tests/plugin-test.cpp`，目标是 LWE。Tizen Chromium 插件缺少覆盖 Context、Cookie Manager、Create 和 Destroy 的已存 ARM 无设备入口。后续若取得可用的隔离 EWK/Wayland 功能入口，应先固定显示/服务依赖，两边都跑四个查找接口与创建/销毁，再做网页最小功能对照。QEMU 为 NOT_TESTED。
