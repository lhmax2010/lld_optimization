# G-7 待核排名前五

五个包均为 `LLD_MARKER_ORIGIN_UNKNOWN`。可省字节是尚未扣除运行时查找入口的静态代理值。源码按包只查看一个文件。[排名数据](candidates.csv) · [源码 URL、VCS 与 SHA-256](source-lookups.csv)

| 排名 | 源码包 | DSO 数 | 静态代理值（B） | 加载器候选和单文件结果 |
|---:|---|---:|---:|---|
| 1 | nnstreamer | 19 | 1,009,539 | `libnnstreamer-single.so` 含过滤器目录和命名前缀。 `nnstreamer_subplugin.c:108–134,151–167` 从配置取得路径后用 `g_module_open` 加载，依靠初始化自动注册。此文件无固定 `dlsym` 名，整个包的查找闭包为 UNKNOWN。 |
| 2 | openusd | 1 | 268,073 | `libusd_ts.so` 无镜像路径字面量命中，加载器和 `dlsym` 均 UNKNOWN。固定 VCS 的单文件 URL 返回 HTTP 404。 `openusd-devel` 发布 `pxrTargets*.cmake`，SDK 暴露待确认。 |
| 3 | eventsystem | 2 | 194,500 | `libevent-system-daemon.so` 含 `/usr/share/esd/mod` 和 `ESD_GET_MODULE`。 `module_runner.cc:63–110` 枚举目录下的 `.so`，用 `dlopen` 和固定 `dlsym("ESD_GET_MODULE")`。镜像 `libesd-mod-group.so` 确实导出该名。另一个 479 B 的 package-manager metadata 插件查找闭包为 UNKNOWN。 |
| 4 | singleo | 1 | 104,977 | 谁加载 `libsingleo_service.so` 为 UNKNOWN。它自身有 `libsingleo-example-plugin.so` 和 `dlopen` 证据，关系方向是向下加载。 `TaskManager.cpp` 未找到 `dlopen` 或 `dlsym` 调用。 `singleo-devel` 的 `singleo.pc` 与此库的关系待确认。 |
| 5 | dali3-extension | 5 | 99,210 | `libdali3-adaptor.so.3.0.0` 中有 Web Engine 插件文件名，镜像内别名指向对应 Chromium 插件。 `web-engine-impl.cpp:57–71,110–134,155–195` 构造插件名并查询 `GetWebEngineContext`、`GetWebEngineCookieManager`、`CreateWebEnginePlugin`、`DestroyWebEnginePlugin`，四个名字皆由该插件导出。其余四个 DSO 的查找闭包为 UNKNOWN。 |

第六名 `tizen-action` 有 22 个 DSO 和 65,772 B 代理值。镜像 `tizen-action-plugin-launcher` 有插件文件名字面量；源码核查限于前五名。
