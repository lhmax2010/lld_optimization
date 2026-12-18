# eventsystem 0.1.63-1

**NOT_BUILD。** ESD group 是全局加载模块，也为已发布测试 ELF 提供符号。唯一叶子 metadata 插件的导出全部属于加载器接口，静态代理值 **0 B**。[依赖图](graph.csv) · [估算](estimate.csv)

## 查找闭包

| DSO | 加载器和路径规则 | 可枚举符号 |
|---|---|---|
| `libesd-mod-group.so` | esd 的 `src/esd/module_runner.cc:63–110` 枚举配置目录下的 `.so`，用 `RTLD_LAZY` 和 `RTLD_GLOBAL` 加载。镜像 `libevent-system-daemon.so` 同时含 `/usr/share/esd/mod` 和入口名。 | **PASS**。固定 `ESD_GET_MODULE`，镜像已导出。 |
| `libeventsystem-plugin.so` | `pkgmgr-server` 的 `src/server/server_configuration.hh:29` 指定 `/usr/share/parser-plugins`。安装包的 `eventsystem-plugin.info` 将 `http://tizen.org/metadata/system-event/conf` 映射到 `/etc/package-manager/parserlib/metadata/libeventsystem-plugin.so`。`app-installers/src/common/plugins/plugin.cc:27–37` 按配置路径以 `RTLD_LAZY` 和 `RTLD_LOCAL` 打开，`metadata_plugin.cc:103–120` 提供固定 action 表。 | **PASS**。`PKGMGR_MDPARSER_PLUGIN_` 加 `INSTALL`、`UPGRADE`、`UNINSTALL`、`RECOVERINSTALL`、`RECOVERUPGRADE`、`RECOVERUNINSTALL`、`CLEAN`、`UNDO`、`REMOVED`、`CLEANUP`。前九个已导出，`CLEANUP` 在发布版缺省，`plugin.h:46–59` 对缺失回调记录后跳过。 |

同时核对了 pkgmgr-info 的旧路径 `src/parser/src/pkgmgr_parser_deprecated.c:1505–1557,1660–1679`。它由 `mdparser_list.txt` 的 tag 拼接 metadata DSO 路径，固定查 `INSTALL`、`UPGRADE`、`UNINSTALL` 三项，且 Baseline 镜像的旧清单无 eventsystem 项。新路径是判断此插件闭包的依据。[全树查找调用点](lookup-sites.csv) · [公开源码和 RPM](public-inputs.csv)

## 依赖、注入和功能

- 镜像内这两个 DSO 的直接使用者均为 0。发布的 ARMv7l `eventsystem-unittests` 带 `DT_NEEDED: libesd-mod-group.so`，包含实际符号导入。group 同时在 ESD 进程中全局加载，故保持独立。包内公共 `libeventsystem.so.0` 也保持原样。[包内测试边](package-test-edges.csv)
- `eventsystem.spec:113–125` 用 CMake 配置后执行 make 和 ctest。 `modules/group/CMakeLists.txt` 定义 group；`parser_plugin/CMakeLists.txt:3–24` 定义单独的 metadata SHARED 目标。可只改 spec，在 CMake 生成 Unix Makefiles 后向唯一的 `CMakeFiles/eventsystem-plugin.dir/link.txt` 追加两个选项，确认路径、输出和一次命中后再链接。对 metadata 保留九个已发布接口后，无可裁剪条目。
- Unified `20261214.135307` 对应的两个 DSO 的 RPM NEVR、VCS 及已发布 ELF SHA 均与保存镜像一致。Base `20261214.053108` 同源依赖求解 **231** 项，缺失 **0**。[快照对齐](snapshot-matches.csv) · [求解摘要](summary.json)
- group 自带 `eventsystem-unittests`，其中 `retained_event_test`、`event_service_test` 和 `privilege_test` 覆盖 group 对象方法，可作为 ARM 用户态功能入口，但它直接链接 group。集成测试要启动和检查完整 ESD 服务。metadata **NOT_AVAILABLE**：包内 ctest 没有加载实际 metadata 叶子，app-installers 的 parser smoke 使用自带测试插件。QEMU 结果为 NOT_TESTED。
