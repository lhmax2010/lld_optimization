# T1 两份静态 TFLite 的来源与共享库估算

**SAME_SOURCE。** 两个 ARMv7l Baseline 链接的是同一份 `/usr/lib/libtensorflow2-lite.a`。提供者为 Unified `20261214.135307` 的 `tensorflow2-lite-devel-0:2.18.0-1.armv7l`，SRPM 为 `tensorflow2-2.18.0-1.src.rpm`，VCS `platform/upstream/tensorflow2#ea3f134d35fc64667c2eebd72992bbb3c8e0069d`。两个归档的 SHA-256 均为 `9752b1e5b1f0ea7dfd0c590861933ac266a62e4a6641f04bb293c27a21737038`。缓存 RPM SHA-256 为 `ea15c2cd28792c537e6ba11a3d9287b1c2db310789fc3b6b67351ee168f83503`。[公开 RPM](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261214.135307/repos/standard/packages/armv7l/tensorflow2-lite-devel-2.18.0-1.armv7l.rpm)

| DSO | 已保存的实际参数 |
|---|---|
| inference-engine-tflite | `-I/usr/include/tensorflow2`，Clang `-Os -mthumb -mfpu=neon -mfloat-abi=softfp -fPIC`。CMake 通过 `-ltensorflow2-lite` 进入 LLD 搜索路径，归档提取记录给出目标根内的 GCC 相对路径别名。 |
| nnstreamer TFLite filter | `-I/usr/include/tensorflow2/`，相同 ARM/Thumb ABI，`-std=c++17`，`TFLITE_VERSION=2.18.0`。编译启用 INT8、INT16、FLOAT16、COMPLEX64 及 XNNPACK/GPU/NNAPI/外部委托接口宏。Meson 在 start/end group 中传入绝对归档路径。 |

实际 LLD argv 已展开，两侧均无 `@response` 条目。以保存的 accelerator LLD 和原始 argv 复放，每侧增加 `--why-extract` 和 `-Map`，输出改到私有目录并在校验后删除。inference 首次因只读根中的 CMake `--dependency-file` 写入失败；将该诊断文件重定向到私有目录后重试一次。两侧成功输出均与保存的未 strip DSO 逐字节一致。[链接身份及参数](link-identities.json)

| 归档贡献 | inference-engine-tflite | nnstreamer TFLite filter |
|---|---:|---:|
| 抽取成员数 | 1,040 | 1,042 |
| 共有 1,040 个成员的 .text | 6,288,468 B | 6,288,348 B |
| 共有 1,040 个成员的 .rodata | 54,248 B | 54,208 B |
| 独有成员数 | 0 | 2 |
| 独有 .text / .rodata | 0 / 0 B | 2,688 / 0 B |

独有的两个成员是 `nnapi_delegate_disabled.cc.o`（1,232 B .text）和 `external_delegate.cc.o`（1,456 B .text）。归档中有重名成员，按 armap 的触发符号、归档头偏移和 ELF 输入节区分。统计范围为直接归属到成员的实际 output .text/.rodata；LLD 的合并字符串和节间对齐不计入。相同输入节按两侧较小保留长度计 `6,341,911 B`，这是共享边界的输入节代理量。[逐成员](members.csv) · [汇总](member-summary.json)

**已发布共享运行库：无匹配。** 按两套快照经校验的 primary/filelists 搜索 TensorFlow/TFLite 分包和运行库文件名。该 2.18.0 源只发布归档、schema 和工具。镜像中有两个静态嵌入的插件，未发现独立运行库或其 DT_NEEDED 使用者。独立库文件名、大小、SONAME、导出为不适用。两插件当前导出的 `TfLite*` C 名已登记。[快照文件命中](snapshot-filehits.csv) · [镜像导出](wrapper-tflite-c-exports.csv) · [两套快照元数据 URL 与 SHA](../dynsym_rollout_g7_2026_12_17/metadata-inputs.csv)

**净收益情景估计 4,440,271 B。** 假设可从插件移出已归属的 12,687,960 B；新 DSO 保留输入节并集 6,346,049 B，并按两个现有成品中较大的非归属余量预留 1,901,640 B 给其动态元数据、展开表、其余数据和布局，估计需新增 8,247,689 B。新 DSO 的导出、段和重定位仍待设计，因此数值是静态情景估计，不能作成品保证。[计算输入](estimate.json)

`tensorflow2` owner 需在 spec 及构建配置中新增带 SONAME 的共享运行时和可选 pkg-config 入口，维持现有归档合同。 `inference-engine-tflite` owner 需修改 spec 的依赖及 `CMakeLists.txt:13` 的 TFLite 依赖映射。 `nnstreamer` owner 需修改 spec 的分包依赖及 `ext/nnstreamer/tensor_filter/meson.build:190,249–254` 的 TFLite2 依赖。两侧现有外部导出、委托注册和多库共存仍需 ABI/功能验证。
