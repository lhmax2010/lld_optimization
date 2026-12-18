# 动态符号裁剪（dynsym）推广总结（2026-12-11 至 2026-12-18）

**范围**：研究阶段，不提交正式评审。平台为 Tizen headed ARMv7l，主机 GBS 构建 + QEMU 8.2.2 功能验证，**未上真机**（证据等级 E4）。
**读数说明**：体积为 ELF 或运行时 RPM 的静态字节，Baseline 与 Candidate 只差一个链接参数。

## 1. 方案

**问题**：许多 DSO 默认导出全部非 static 符号。对只通过 `dlopen` + 固定入口名使用的插件，以及只有少数已知使用者的库，绝大多数导出符号没有任何使用者，却占用 `.dynsym`、`.dynstr`、`.gnu.hash`，并阻止链接器回收只被导出引用的代码。

**改动**：只改 spec，不改源码和上游构建文件。在目标 DSO 的最终链接上追加

```
-Wl,--version-script=<匿名 map: { global: <白名单>; local: *; }> -Wl,--undefined-version
```

非目标 DSO 的链接不变。白名单由脚本从镜像和包内数据生成，规则如下：

| 规则 | 保留为全局的名字 |
|---|---|
| 入口 | 加载器在全部源码中 `dlsym` / `g_module_symbol` 查找的名字（必须固定、可全部枚举） |
| D-2 | 镜像中任何使用者导入的名字 |
| D-11 | 包内构建期使用者（测试、工具）导入的名字 |
| D-13 | 多个 DSO 定义的非函数符号（OBJECT、TLS、COMMON、NOTYPE、`_ZGV`、`_ZZ`、`_ZTI`/`_ZTS`、`_ZTV`/`_ZTT`/`_ZTC`），以及包外 DSO 也定义的非函数符号 |

D-13 来自 gRPC 的教训：两个 DSO 各自隐藏了同一个静态对象及其 guard，导致重复注册。多处定义的函数可以隐藏；剩余风险是跨 DSO 比较函数地址。

**代价**：每个包一次 spec 修改和一份生成的 map；构建时间不变；运行时无额外开销。SDK 库（有外部直接链接者或 `-devel` 开发链接）不在本方案范围内。

## 2. 准入与验证门槛

1. **Baseline 准入**：不修改的 Baseline 构建必须与一个仍可下载的快照中已发布 RPM 的 ELF **逐字节一致**，并记录实际调用的链接器与 LLD 二进制 SHA（证明是 Tizen 工具链 LLD）。快照会轮转下线，输入 RPM 先冻结为本地仓库。
2. **单变量**：Candidate 的编译 argv 全部一致；链接 argv 只有目标 DSO 多出 map 参数；其他 ELF 逐字节一致。
3. **静态**：严格 ABI（SONAME、DT_NEEDED、版本需求、RPM Requires/Provides、runpath、加固标志）；强未定义符号 100% 可解析；入口名保持全局；构造函数（`.init_array`）不变。
4. **功能（QEMU）**：两边用同一输入，按真实加载方式加载本边产物，输出逐字节一致或测试通过集合一致；只在 Candidate 失败即 FAIL；两边都失败的按组件问题记录并停止，由 PM 决定是否加对称测试补丁。

## 3. 结果（5 个包，均 PASS）

| 包 | 目标 | ELF 变化 | 运行时 RPM 变化 | 功能验证 |
|---|---|---:|---:|---|
| gRPC | 23 个 DSO | −8,666,152 B（−35.81%） | −1,585,476 B（−30.74%） | 客户端/服务端回环，无重复注册 |
| inference-engine-tflite | 后端插件 1 个 | −1,185,404 B（−14.38%） | −190,496 B（−8.37%） | 推理输出 12/12 逐字节一致（两边加同一测试补丁） |
| nnfw | 后端插件 3 个 | −1,504,728 B（−40.18%） | −107,232 B（−7.95%） | cpu/ruy 非零输入推理一致；train 工厂 `RTLD_NOW` 加载 |
| webapi-plugins | 叶子插件 40 个 | −1,538,900 B（−10.72%） | −222,620 B（−8.93%） | 插件描述文件一致；39/40 `RTLD_NOW`（Bluetooth 为组件原有缺陷） |
| nnstreamer | TFLite filter 1 个 | −1,182,300 B（−14.34%） | −190,688 B（−8.37%） | 3 个 TFLite 单元测试 31/31 通过，两边集合一致 |
| **合计** | | **−14,077,484 B** | **−2,296,512 B** | |

节省主要来自 `.dynstr`（通常 −85% 至 −98%），其次是 `.dynsym`、`.gnu.hash`；gRPC 和 TFLite 还回收了只被导出引用的 `.text`。

## 4. 不做或暂缓的

| 对象 | 原因 |
|---|---|
| OpenUSD、nntrainer、ICU、dali3-ui-foundation | SDK 库，有外部直接链接者 |
| vc-engine、stt-engine | 很可能是预编译产物 |
| V8 / Chromium | 使用自带 LLD，不受 Tizen LLD 改动影响 |
| eventsystem、dali3-extension、singleo | 可省字节为 0 或很小，或没有无设备功能测试，或加载器不明 |

## 5. 需要组件 owner 处理的问题（推广中发现，与裁剪无关）

1. **inference-engine-tflite**：`src/inference_engine_tflite.cpp:139` 在偏移 0–3 检查 `TFL3`，标准 FlatBuffer 标识在 4–7（`flatbuffers/buffer.h:160–164`），发布版无法加载标准模型。
2. **nnfw**：唯一训练示例 `tools/circle_plus_gen/example/sample_tparam.circle` 使用运行库不支持的 `sparse_categorical_crossentropy`，在 `TrainInfoLoader.cc:73–75` 被拒绝。
3. **webapi-plugins**：Bluetooth 插件引用的 `picojson::value::is<long>()` / `get<long>()` 在整个包中没有定义（`src/bluetooth/bluetooth_util.cc:36–42`，`src/common/picojson.h:340–380` 在 ARM32 缺 `long` 特化），首次调用 `GetListenerHandle` 时会因符号缺失失败。

## 6. 后续线索

- `libinference-engine-tflite.so` 与 `libnnstreamer_filter_tensorflow2-lite.so` 各约 8.2 MB，各自静态嵌入一份 TensorFlow Lite（`.text` 各约 6.3 MB）。2026-12-11 的全镜像普查发现两者逐字节相同的函数体只有 438,088 B，另有最多 2.02 MB 仅地址不同，说明两份的版本或编译参数可能不同。改用共享运行库的实际收益需要先做只读核查（来源、版本、编译参数、是否有共享库包）后才能估计，不能直接按 6 MB 计。
- 真机：本次未上真机。符号表缩小对加载时间和内存的影响需要在真机上测量。
- 正式评审前需补齐：每个包的 spec 补丁整理、白名单生成脚本整理为可复用工具。

证据目录：`experiments/grpc_dynsym_preflight_2026_12_11/`、`experiments/dynsym_rollout_g2_2026_12_17/` 至 `experiments/dynsym_rollout_g9_2026_12_18/`；任务书 `pm/CODEX_TASKS_2026-12-1*_DYNSYM_G*.md`。
