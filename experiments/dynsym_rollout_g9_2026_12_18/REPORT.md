# G-9 nnstreamer TFLite filter 导出裁剪

## 1. 冻结输入 — PASS

Unified `20261214.135307` 的 build.xml 指向 Base `20261214.053108`。按 G-8 ARMv7l 求解结果冻结 **345** 个依赖，**290** 个按 SHA 复用，**55** 个从这对公开快照补下载。依赖 NVR 与发布构建日志 **345/345** 相同，离线重建本地仓库元数据后求解保留同一套 345 个 RPM 身份。包和原始项目配置均通过 SHA-256 校验。

基准对照包括同源的 **29** 个已发布 ARMv7l/noarch RPM，其中 21 个此次补下载，8 个按 SHA 复用。原始 SRPM 为 `nnstreamer-2.7.0-0.src.rpm`，VCS 为 `52db30a309878353f0282a2d781e82ebcb619f00`。发布日志记录 Clang/LLD 22.1.8 和 `ninja -C build -j8`，隔离构建两边沿用八个 Ninja jobs 和单包调度。

[依赖 URL 与校验](frozen-inputs.csv) · [发布 RPM URL 与校验](published-rpms.csv) · [输入摘要](freeze-summary.json) · [公开构建日志身份](publication-log.csv)

## 2. 原版 Baseline — PASS

首轮隔离入口在 %build 前发现 GBS 的本地源码落点不存在。按 G-6 的已验证入口，在新的隔离根预置与原始 SRPM 一致的三个文件，进行一次环境重试。实际 %build 执行一次，GBS 退出 0。

本地构建与公开快照的 **29/29 非调试 RPM** 包名集合一致，**104/104 ELF** 逐字节一致，覆盖测试 RPM 的 ELF。filter 最终链接各有一次 target `/usr/bin/ld.lld` 和 accelerator `/emul//usr/bin/lld` execve。Meson 识别 Clang/LLD 22.1.8。目标 LLD SHA 为 `f31dd87b1262de96c418cb6cbfb1459279312d59afd79c25af454224044b4342`，加速 LLD SHA 为 `95c7d1dad5a48978671416e329a63ba3140a40818f8cfa30394319c0667d2792`。目标与加速 Clang 的哈希也已记录。

[ELF 对照](baseline-elf.csv) · [工具链与构建摘要](baseline-summary.json)

## 3. Candidate 单变量审计 — PASS

Candidate 构建一次，退出 0。原始 tar 和 manifest、345 个已安装包及四个 Clang/LLD 二进制哈希均一致。spec 在 Meson 生成 Ninja 后仅给 TFLite filter 的那条 `cpp_LINKER` 边增加匿名 map 和 `--undefined-version`。两个参数在 target/accelerator 的 Clang 和 LLD 四层均各出现一次，其输出均为该 filter。

653 条编译和 524 条链接记录做多重集逐 token 对比。只归一化 Meson 与 Clang 配置探针已确认的随机临时目录/文件名，并从唯一批准链接的四层 argv 中剔除这两个新增参数。其余 token 一致，其他 **103/103 ELF** 字节完全一致。

白名单保留 **1,856** 个名字，拟隐藏 **7,365** 个。按 2,837 个镜像 ELF 和 458 个原构建 ARM ELF（包括测试）登记导入、公共 C 名及 D-13 非函数同名定义，显式覆盖镜像 `libinference-engine-tflite.so`。冻结依赖实际提供 `libtensorflow2-lite.a`，将其非函数同名定义也纳入保护；原 filter 中两个可选 GModule hook 都缺省。

[spec diff](nnstreamer-spec.diff) · [白名单](filter-allowlist.csv) · [map 摘要](map-summary.json) · [argv 审计](candidate-audit.json) · [对照 ELF](control-elf.csv)

## 4. 静态检查 — PASS

| 指标 | Baseline B | Candidate B | 差值 B |
|---|---:|---:|---:|
| filter ELF | 8,243,264 | 7,060,964 | −1,182,300 |
| .dynsym | 153,488 | 35,600 | −117,888 |
| .dynstr | 902,784 | 112,409 | −790,375 |
| .gnu.hash | 62,504 | 13,392 | −49,112 |
| .text | 6,305,668 | 6,233,952 | −71,716 |
| .rodata | 278,452 | 278,452 | 0 |
| filter 运行时 RPM | 2,277,252 | 2,086,564 | −190,688 |

ELF 减少 **14.34%**，运行时 RPM 减少 **8.37%**。严格 ABI PASS，含 SONAME、顺序一致的 DT_NEEDED、版本需求、RUNPATH、RPM Requires/Provides、受保留导出及硬化属性。Candidate 去除三个 `std::bad_function_call` 的 GLIBCXX_3.4.15 强导入，没有新增强导入；Baseline **367/367**、Candidate **364/364** 均在各自 DT_NEEDED 闭包解析。两边 `.init_array` 均为 **4** 项，索引 1 的 `R_ARM_ABS32` 仍指向 `init_filter_tflite`。尺寸为静态文件数据。

[字节明细](size-ab.csv) · [ABI、构造器和版本化解析](static-summary.json)

## 5. QEMU 8.2.2 功能 A/B — PASS

两边各用本边 RPM 构建的测试程序，使用同一份只读模型/数据目录（63 个文件 SHA 一致）、配置和目标 loader。私有 QEMU 8.2.2 SHA 为 `3e9b54467ec0bce360fc7faa11ab8fc40fa99c2fc6be3e6a1cc6bf5502d4a636`。隔离用户态执行两个重复，12 次测试进程均正常退出。下表为每边每轮的通过/失败数。

| ARM 测试程序 | Baseline | Candidate | 通过集合差异 |
|---|---:|---:|---|
| unittest_tizen_tensorflow2_lite | 12/0 | 12/0 | 0 |
| unittest_tizen_tensorflow2_lite-set | 12/0 | 12/0 | 0 |
| unittest_filter_tensorflow2_lite | 7/0 | 7/0 | 0 |

固定模型推理包含两个 template suite 的 `invoke` 及 pipeline 的量化、浮点和多输入输出模型。Candidate 独有失败和双方共同失败均为 0。单列的 `floatModelXNNPACKResult` 请求 CPU XNNPACK 委托和 4 线程，A/B 两轮共 4/4 通过。独立的物理 GPU/NPU 和线程吞吐验证为 NOT_TESTED。

12/12 动态加载记录证明本边 `/usr/lib/nnstreamer/filters/libnnstreamer_filter_tensorflow2-lite.so` 生成 link map 并执行初始化。加载路径的文件在每次试验前后 SHA 一致。

| 变体 | 实际加载的 filter SHA-256 |
|---|---|
| Baseline | `8f455e2d13345e804cffacff489742c946ea83869b7d8daee472dec121432dbd` |
| Candidate | `6f54b6c93406a2980ad75421f881151c0348220fbe1b527bcd459ecbe2dcd1c4` |

**G-9 PASS**。证据范围为该 ARMv7l RPM、静态兼容性和私有 QEMU 用户态功能。实际设备性能、系统内存和产品级推广为 NOT_TESTED。

[逐进程证据](qemu-trials.csv) · [逐用例状态](qemu-cases.csv) · [模型和输入 SHA](fixture-sha256.csv) · [功能摘要](qemu-summary.json)
