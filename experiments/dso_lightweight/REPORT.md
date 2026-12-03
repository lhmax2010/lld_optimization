# Session D · DSO 裁剪与 C++ 可见性归档

2026-12-02 · Tizen headed ARMv7l

保留 libpsl 和 Bluetooth 的包级候选用于 G0 后的设备验收。关闭 TFLite 当前候选，保留它的体积、ABI 断点及共载绑定证据。本轮新增工作为产物归档、诊断工具验证和设备测试设计。实际 PSS、进程启动成本及实体设备业务结果待测。 [产物和完整哈希](ARTIFACTS.md) · [设备验收](DEVICE_VALIDATION.md) · [诊断工具](../../analysis/dso_diagnose/README.md)

## 实测 A/B

| 对象 | 唯一改动 | ELF 字节 A → B | `PT_LOAD` 文件字节 A → B | 动态导出 A → B | 动态重定位 A → B | RPM 字节 A → B | 处置 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| libpsl | 将已有 `--as-needed` 移到 `-licuuc` 前 | 62,736 → 62,736 | 61,128 → 61,120 | 22 → 22 | 37 → 37 | 53,503 → 53,495 | 保留，待 G0 |
| Bluetooth | 仅在 `tizen_bluetooth` 的 C++ 编译加 `-fvisibility-inlines-hidden` | 1,593,684 → 1,260,072 | 1,592,220 → 1,258,608 | 2,883 → 743 | 3,586 → 1,451 | 尚无实验 RPM | 保留 ELF，待 G0 |
| TFLite | 仅对 `libtensorflow2-lite.a` 使用 `--exclude-libs` | 8,244,356 → 6,905,416 | 8,242,684 → 6,903,744 | 9,195 → 108 | 10,014 → 4,520 | 2,275,611 → 2,054,059 | **STOPPED** |

逐项数据含 `PT_LOAD p_memsz`、`.text`、`.dynsym`、`.dynstr`、`.gnu.hash` 和重定位字节。RPM 数值来自本地同规格 A/B 重打包。各实验的 A 都复现了对应发布 ELF 的可装载节及 LOAD 描述。 [libpsl 指标](evidence/libpsl/metrics.csv) · [Bluetooth 指标](evidence/bluetooth/metrics.csv) · [TFLite 指标](evidence/tflite/metrics.csv)

## libpsl · 保留

A/B 共用对象文件、Clang 22.1.8 和 GNU ld 2.43。建包复现环境的个别 RPM release 略晚于历史发布环境，A 的可装载内容和 LOAD 描述与发布 ELF 相同。B 移除唯一的 `DT_NEEDED` 边 `libicuuc.so.78` 及相应 RPM Requires，保留 22 个动态导出和全部动态导入、重定位、RELRO、NX 栈。ELF 长度相同，`.dynstr` 减少 15 B。 [A argv](evidence/libpsl/A/final-argv.log) · [B argv](evidence/libpsl/B/final-argv.log) · [ELF 布局](evidence/libpsl/elf-layout.json)

在隔离 ARM loader 中，`curl` 实际少加载 `libicuuc.so.78`、`libicudata.so.78`、`libm.so.6` 和 `libstdc++.so.6`。`download-provider`、`inm-manager`、`pushd` 和 `tizen-action-plugin-launcher` 预计各少两项 ICU 库，证据为静态删边模型。设备上其他应用、预加载对象和插件均可能让相关 DSO 留在各自的装载作用域。 [A 装载清单](evidence/libpsl/A/loader-list.out) · [B 装载清单](evidence/libpsl/B/loader-list.out) · [入口与证据级别](evidence/libpsl/entrypoints.tsv)

在 A 中，保留对象 `libgcc_s.so.1` 和 `libpthread.so.0` 的 `__cxa_begin_cleanup`、`__cxa_type_match` 和 `__cxa_call_unexpected` 弱导入均绑定到 `libstdc++.so.6`。B 中这六条已观察绑定失去提供者。隔离探针中的 PSL 规则、ASCII/UTF-8/Punycode、`no IDNA support` 状态及本地 HTTP cookie 允许和拒绝结果一致。设备验收还需覆盖真实服务流程、TLS、C++ 异常传播及取消清理。 [实际 A 弱绑定](evidence/libpsl/A/curl-weak-bindings.txt) · [实际 B 过滤结果](evidence/libpsl/B/curl-weak-bindings.txt) · [诊断回放](evidence/libpsl/diagnostic-replay.json) · [行为回执](evidence/libpsl/B/psl-behavior.out)

## Bluetooth · 保留

Clang/LLD 22.1.8、target sysroot、生成 JavaScript 和发布版 `libtizen_common.so` 共用。20 条 C++ 编译命令各增加同一个选项，实际 linker argv 保持一致。减少的 2,140 个动态导出均为 `WEAK FUNC DEFAULT`，`XW_Initialize` 和 42 个 RTTI、type-name、vtable/VTT 类导出保留。导入、SONAME、`DT_NEEDED`、版本需求、RELRO、NX 栈和 LOAD 对齐均保持。两组均未出现 WX LOAD 或 TEXTREL。ELF 减少 333,612 B，`.text` 字节数持平，缩减集中在动态元数据。 [编译命令比对](evidence/bluetooth/argv-delta.txt) · [ELF 布局](evidence/bluetooth/elf-layout.json) · [验证回执](evidence/bluetooth/validation.json)

ARM loader 按产品代码的 `RTLD_LAZY` 插件模式通过入口、三个 JavaScript 注册入口、四类回调、跨 DSO RTTI、关闭及卸载探针。缺少 Core 时均返回 `XW_ERROR`。隔离环境中强制 `RTLD_NOW` 时 A/B 均报同一个既有 picojson 未定义符号。用实际产品 host 验证原生权限和接口行为仍是准入条件。 [A 执行回执](evidence/bluetooth/A/positive.out) · [B 执行回执](evidence/bluetooth/B/positive.out) · [eager 错误](evidence/bluetooth/B/eager.txt)

Bluetooth 先以 `RTLD_GLOBAL` 装载时，`libcapi-nntrainer.so` 的 `std::type_info::operator==` 提供者由 Bluetooth 变为 `libtizen_common.so`。NNTrainer 先装载时两组均绑定 `libnntrainer.so`，两种顺序下的 RTTI 实际调用均得到同类型相等、异类型不等。实体蓝牙发现、配对、BLE/GATT、回调与生产进程中的共载生命周期待后续验收。 [共载绑定](evidence/bluetooth/cross-dso-bindings.tsv)

## TFLite · 停止

B 获得 1,338,940 B ELF、221,552 B 本地 RPM 和 5,494 条重定位的缩减。工厂、虚调用、销毁、卸载探针通过。B 的 `tflite_plugin_create_delegate` 和 `tflite_plugin_destroy_delegate` 动态查找失败，构成可复现的 ABI 回退。wrapper 先全局装载时，NNFW 的 223 个被观察绑定键中有 109 个更换提供者。NNFW 先装载时为 0。A/B 均拒绝了通过 FlatBuffers 验证的标准模型，正向 CPU/GPU 路径受已有 Baseline 问题阻塞。停止状态和原始路径留档，后续设备方案仅收录 libpsl 和 Bluetooth。 [A 动态查找及工厂回执](evidence/tflite/A/local.out) · [B 回执](evidence/tflite/B/local.out) · [109 条换绑](evidence/tflite/nnfw-provider-changes.tsv) · [停止回执](evidence/tflite/disposition.json)

## Toolchain 推广

1. 在生成器及 final link 层留存实际 argv、工具版本、响应文件、输入哈希及发布 ELF，先接入只读诊断。默认参数以每个目标的实际继承和生效顺序来审查。蓝牙的原 GYP 链接继承 `--as-needed` 和 RELRO，缺少预期的 GC 与 4 KiB 页参数。此项作为诊断线索归档，原 A/B 继续使用与发布版一致的 64 KiB LOAD 对齐。 [Bluetooth 链接诊断](evidence/bluetooth/link-defaults.json) · [只读诊断说明](../../analysis/dso_diagnose/README.md)
2. 仅在目标范围内试行候选。删依赖需要核对真实闭包、版本锚点、构造函数和弱绑定。隐藏导出需要消费者、动态查找、版本化符号、RTTI 和两种共载顺序证据。已确认的 ABI/业务/安全回退直接停止，新增提供者差分进入人工审查。
3. 分别验收包体积、ELF/LOAD、动态装载行为和实机 PSS。设备状态冻结、G0 基线和逐包功能门禁到齐后再评估推广。保留两套可回滚的候选及 A/B 哈希。

## REVIEW V4 全镜像跟进

后续只读统计复用了原镜像、链接日志和 Session D 候选证据。与本轮 A/B 的处置一并使用。 [全镜像潜力统计](image_potential/REPORT.md)
