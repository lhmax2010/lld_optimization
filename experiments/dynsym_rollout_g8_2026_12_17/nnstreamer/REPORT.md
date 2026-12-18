# nnstreamer 2.7.0-0

**BUILD，仅 `/usr/lib/nnstreamer/filters/libnnstreamer_filter_tensorflow2-lite.so`。** 17 个候选叶子的合计代理值为 **954,594 B**，其中该 filter 为 **937,594 B**。其已发布 ELF 与 G-7 镜像逐字节相同，SHA-256 为 `8f455e2d13345e804cffacff489742c946ea83869b7d8daee472dec121432dbd`。[逐 DSO 估算](estimate.csv) · [公开输入](public-inputs.csv)

## 查找闭包和依赖图

- **2 个 GStreamer 插件**。core `gst/gstplugin.c:701–735,895–913` 对 basename 去掉前缀，连字符改为下划线，生成 `gst_plugin_datarepo_get_desc` / `gst_plugin_edge_get_desc`，然后可回退至 `gst_plugin_desc`。镜像两个插件均导出主入口。静态注册入口 `gst_plugin_*_register` 随其他 C 链接名保留。GModule 还可探测固定的 `g_module_check_init` 和 `g_module_unload`，本组保存 ELF 均未导出这两个名字。
- **16 个子插件**。 `gst/nnstreamer/nnstreamer_subplugin.c:108–134,151–167` 从配置取路径，以 `G_MODULE_BIND_LOCAL` 打开，通过构造器登记的注册表按类别和名称取得实现。子插件机制不查询专用符号，两个 GModule 可选名如存在则保留。TFLite filter 的构造器位于 `ext/nnstreamer/tensor_filter/tensor_filter_tensorflow_lite.cc:307`。
- **1 个共享辅助库** `libnnstreamer_flatbuf.so`。 `ext/nnstreamer/extra/meson.build:20–31` 发布普通库并将其用于 `link_with`，列入保护范围。
- 整棵 nnstreamer native 源码的其他查找路径为：`confchk` 对主插件查 `nnsconf_dump` / `nnsconf_subplugin_dump`；custom filter 查 `NNStreamer_custom`；gRPC 加载器查 `create_instance`；QNN 对后端或模型查 `QnnInterface_getProviders`、`QnnModel_composeGraphs`、`QnnModel_freeGraphsInfo`；Vivante 对模型库查 `vsi_nn_CopyDataToTensor`、`vnn_ReleaseNeuralNetwork`、`vsi_nn_RunGraph`、`vnn_PostProcessNeuralNetwork`、`vnn_CreateNeuralNetwork`、`vsi_nn_VerifyGraph`、`vsi_nn_DumpGraphNodeOutputs`。这些路径指向主插件、custom、gRPC 或外部模型后端。18 个插件的目标内查找名均可枚举。[调用点索引](lookup-sites.csv)
- 镜像 19 个候选均无 `DT_NEEDED` 进入边。已发布 `nnstreamer-unittests` 的 `libcppfilter_test.so` 和 `unittest_cppfilter` 都对 `libnnstreamer_filter_cpp.so` 有 `DT_NEEDED`，所以该 filter 作为提供者保护。载入路径中的其余子插件为局部加载。主插件和 single runtime 等包内公共依赖保留。[依赖图](graph.csv) · [包内测试边](package-test-edges.csv) · [包内其他对照](extra-package-controls.csv)

## 注入、Baseline 和功能门槛

- 原 spec 执行 Meson 配置后在 `%{builddir}` 运行 Ninja（`nnstreamer.spec:995–1026`）。各插件在对应目录的 `meson.build` 以独立 `shared_library` 生成。TFLite filter 来自 `ext/nnstreamer/tensor_filter/meson.build:252`。可以只改 spec，在 Meson 生成 Ninja 后定位唯一该 DSO 的 link edge，追加匿名 map 和 `-Wl,--undefined-version`。生成边、真实 argv 和其他 ELF 的 SHA 留给后续构建确认。
- 指定快照 **19/19** DSO 的 RPM NEVR 和源码 VCS 对齐。OBS ARMv7l 选中 **345** 个依赖，缺少提供者 **0**。解析器在第 230 行不能展开构建期 shell 宏，依赖求解退出 0。 `pkgconfig(edgetpu)` 只在 aarch64/x86_64 有提供者；`nnstreamer.spec:88–92,290–292,893–898` 对 ARMv7l 关闭 Edge TPU、跳过其 BuildRequires，并传 `-Denable-edgetpu=false`。该情况涉及 64 位的 edgetpu 可选子包。当前 profile 的 TFLite2 使用独立的 `tensorflow2-lite-devel`。[快照对齐](snapshot-matches.csv) · [解析摘要](summary.json)
- **TFLite 功能测试 AVAILABLE，QEMU NOT_TESTED**。发布测试 RPM 的三个 ARM ELF 已确认：`unittest_filter_tensorflow2_lite`、`unittest_tizen_tensorflow2_lite`、`unittest_tizen_tensorflow2_lite-set`。后两者的模板经 single API 以 `framework=tensorflow2-lite` 选用 filter，包含固定的 MobileNet 和 `add.tflite` 模型；前者覆盖 GStreamer pipeline。三者的 DT_NEEDED 均无该 filter。以后两边各用同一份模型、输入、目录配置及私有 QEMU 8.2.2，核对实际加载 DSO 的路径与哈希，要求注册和推理均成功，固定 workload 的输出一致。线程、委托和硬件相关用例单列。[功能覆盖表](functional-gates.csv)
