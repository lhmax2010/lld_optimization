# Tizen 动态导出白名单重放

使用 Python 3 标准库和 `llvm-readelf` 读取冻结 ELF 与证据。每个目标生成原格式的匿名 version script、私有的逐规则名字清单 `*.rules.json` 及 `summary.json`。已发布的 map 只作为外部验收参考。

## 一包一条命令

从研究仓库根目录运行。下面的变量由本地操作员填写，输出目录必须为新目录。`LLVM_READELF` 指向可按 GNU readelf 格式输出的 `llvm-readelf` 入口。使用符号链接时保留入口名称。

```bash
python3 tools/dynsym_allowlist/dynsym_allowlist.py --config tools/dynsym_allowlist/configs/grpc.json --readelf "$LLVM_READELF" --baseline-root "$GRPC_D10_PAYLOAD" --build-root "$GRPC_D10_CMAKE_BUILD" --trace "$GRPC_D10_EXECVE" --image-root "$D13_NUMBERED_ELF" --inventory "$D13_IMAGE_CSV" --bindings experiments/grpc_dynsym_preflight_2026_12_11/consumer-bindings.csv --consumer-root "$GRPC_D11_CONSUMERS" --out "$OUT/grpc"
python3 tools/dynsym_allowlist/dynsym_allowlist.py --config tools/dynsym_allowlist/configs/inference-engine-tflite.json --readelf "$LLVM_READELF" --baseline-root "$G3_PAYLOAD" --image-root "$G2_ROOTFS" --image-index "$G2_ELF_INDEX" --out "$OUT/inference-engine-tflite"
python3 tools/dynsym_allowlist/dynsym_allowlist.py --config tools/dynsym_allowlist/configs/nnfw.json --readelf "$LLVM_READELF" --baseline-root "$G4_NNFW_PAYLOAD" --build-root "$G4_BUILD" --image-root "$G2_ROOTFS" --image-index "$G2_ELF_INDEX" --out "$OUT/nnfw"
python3 tools/dynsym_allowlist/dynsym_allowlist.py --config tools/dynsym_allowlist/configs/webapi-plugins.json --readelf "$LLVM_READELF" --baseline-root "$G6_COMMON_PAYLOAD" --build-root "$G6_OUT_DEFAULT" --ninja "$G6_OUT_DEFAULT/build.ninja" --image-root "$G2_ROOTFS" --image-index "$G2_ELF_INDEX" --out "$OUT/webapi-plugins"
python3 tools/dynsym_allowlist/dynsym_allowlist.py --config tools/dynsym_allowlist/configs/nnstreamer.json --readelf "$LLVM_READELF" --baseline-root "$G9_PAYLOADS" --build-root "$G9_MESON_BUILD" --ninja "$G9_MESON_BUILD/build.ninja" --archive "$G9_TFLITE_ARCHIVE" --image-root "$G2_ROOTFS" --image-index "$G2_ELF_INDEX" --out "$OUT/nnstreamer"
```

- `GRPC_D10_PAYLOAD` 和 `GRPC_D11_CONSUMERS` 各自保留 guest 路径。D‑13 的 `image-elf` 目录按原镜像 CSV 排序，筛选包外 ET_DYN 后从 0 编号。工具逐条核对这些 ELF 的 SHA。输出名仍为 `d10-allowlist.map`，内容使用 D‑13。
- `G2_ROOTFS` 与 `G2_ELF_INDEX` 分别是 G‑2 的镜像解包目录和私有 `elf-index.json.gz`。后者保留 G‑2 的导入、导出类型和 DSO 分类，工具核对目标的镜像文件与索引 SHA。G‑3 沿用 G‑2 镜像导出的候选集合和两处经源码确认的入口。
- `G4_BUILD` 为 nnfw 的 `build` 目录，包含 `obj` 和 `out`，`G4_NNFW_PAYLOAD` 为已解包的 nnfw 主包。G‑6 读取 common profile 的已解包插件和 `out/Default` 中的已链接 ELF，并记录 Ninja 文件身份。G‑9 读取 Baseline 单 RPM 各自的解包目录、Meson `build`、原 Ninja 文件，以及冻结 TFLite RPM 提供的静态归档。

## 生成规则与原实现差异

| 规则 | 保留方式 |
|---|---|
| Entry | 配置中的可枚举入口，带文件和行号。可选 hook 在实际定义时保留。 |
| D‑2 | gRPC 使用原镜像绑定表并逐个核查导入，沿用原公共 C 前缀与 C++ 命名空间谓词。其余包按 G‑2 全镜像导入名保留目标导出。G‑3、G‑6 和 G‑9 还保留非 C++ mangled 名，G‑3 另沿用 inference 命名空间筛选。 |
| D‑11 | gRPC 扫描 45 次已保存的 LLD 调用，保留包内提供的导入和 build-only DSO 的导出。nnfw 扫描最终链接 ELF 并跳过 CMake 探测命名。G‑6 扫描原图目录下的最终链接 ELF。G‑9 扫描 Baseline payload 和 Meson 构建下所有原生 ARM ELF，包含原入口使用者。G‑3 的第二阶段沿用 G‑2 名单和入口闭包，未执行独立构建期导入筛选。 |
| D‑13 | 对象、TLS、COMMON、NOTYPE 和原有的 C++ ABI 数据前缀进入同名判定。gRPC 合并包内提供者类型，分别查多 DSO 和镜像包外定义。nnfw、G‑6 用目标类型与 G‑2 的其他镜像 DSO 定义。G‑3 用 G‑2 的目标类型。G‑9 合并目标、同名镜像 DSO、其他包内 ELF 和冻结归档的类型。 |

原 gRPC 的 D‑2 谓词基于 GNU demangler 的展示文本。LLVM 对局部 RTTI 显示外围函数返回类型，还可能把 libstdc++ 调用辅助模板的嵌套替换项呈现为返回类型。工具按原显示语义归一化这两类。后者的返回类型取自该模板的第一个类型实参，与冻结 GCC 14.2 头文件 `bits/invoke.h:58–60` 相符。代码不以单个导出名作特例。

`rules.public_names` 与 `rules.image_collision` 选择上述差异，`consumers.mode` 选择输入集合。向新包扩展时写目标 DSO 的逻辑路径和 map 输出名、经源码验证的入口、使用者选取方式和规则开关。入口以外的名字由采集结果导出。先固定输入 SHA，再比较独立运行生成的 map。

## 适用边界

公共 SDK 库需要额外 ABI 合同，动态计算且不可枚举的入口也超出本工具的覆盖范围。字节匹配只验证历史白名单的可重放性。部署前的链接、ABI 和功能门槛仍按包执行。私有 `summary.json` 包含 llvm-readelf 调用路径及 SHA、工具 SHA 和输入文件 SHA，发布时去掉本机路径并仅保留聚合哈希和计数。逐规则名字清单与不匹配名字留在本地。
