# Codex 任务书：动态符号裁剪第二个包 `inference-engine-tflite` 构建 A/B（G-3）

日期：2026-12-17。Codex 线：[LLVM/LLD 线]。主机 GBS 构建加 QEMU 验证，不连接设备。遵守 `pm/CODEX_TOKEN_RULES.md`。

## PM 对 G-2 的审核结论（cfedcae、837c05c、53f648f）

**G-2 的统计和排序采信。**
- 试点选 `inference-engine-tflite`（单一 DSO，代理值 941,026 B），备选 `nnstreamer-tensorflow2-lite`，PM 同意。
- OpenUSD 虽然排第一，但它是公开 SDK，又有 19 个直接导入者，ABI 风险大，留到以后再做。
- vc-engine 和 stt-engine 可能是厂商预编译的库，无法重建，排除。

**"0/10 通过准入"是 PM 门槛设计的问题，不是这些包本身不可做。** G-2 要求重建结果与 Baseline 镜像逐字节一致。但镜像对应的快照已经滚动下架（gRPC 已证实这一点），这个要求对几乎所有包都无法满足。

**新的 Baseline 规则（PM 决定，从 G-3 开始适用）：**
- A/B 的两边用同一个现存公开快照对构建，输入完全相同，只差 map；
- 对齐对象从"与镜像一致"改为"与该快照发布的 RPM 一致"：Baseline 运行时 ELF 必须与这个快照**已发布的**同名 RPM 中的 ELF 逐字节一致；
- 这条门槛不放宽，只是换成一个能复现的对齐对象。镜像中的数字只用作代理参考，不再作为 A/B 的基准。

**链接器身份：** 以本次构建的 execve 记录为准（同 gRPC D-10），不再依赖镜像里的标记。

**使用者闭包：**
- 对一个通过 `dlopen` 加载的后端插件，按符号名访问的只有 `dlsym` 取的那几个入口函数，其余调用都经过 C++ 虚函数表，不按符号名查找。
- 配置文件只决定加载哪个后端文件，不改变需要哪些符号。所以闭包的关键，是从加载方源码中确认它调用 `dlsym` 时用了哪些名字。
- 镜像中 `DT_NEEDED` 指向本库的使用者为 0；含本库文件名字符串的 ELF 只有一个，即 interface 库。

**7,333 个与包外 DSO 同名的函数会被隐藏。** 这些主要来自 NNStreamer TFLite 中另一份静态内嵌的 TFLite，两份的源码版本不同。
- 隐藏后，两个库同时加载时，各自调用自己那份函数，不再跨库抢占。这对两份不同版本的副本来说更安全。
- 非函数符号仍按 D-13 规则保留为 global。

## 第 1 步：确认使用者闭包（只读）

- 从公开源码只读获取 `inference-engine-interface` 的源码：用与 Baseline 相同的 VCS 提交，或第 2 步所选快照中的 SRPM。列出它对后端调用 `dlsym` 时用到的全部名字，以及传给 `dlopen` 的路径或名字是怎样拼出来的。
- 同样从 `inference-engine-tflite` 的源码中确认：
  - 有没有其他导出 API 被别的包按名字使用；
  - 构建中是否链接了包内的测试程序或工具（即构建期使用者）；
  - 现有的 CMake 链接参数中，是否已经有 version script 或 visibility 设置。
- 门槛：`dlsym` 的名字全部落在白名单里 → PASS。有计算出来的、无法枚举的 `dlsym` 名字 → STOP。

## 第 2 步：选快照并冻结输入

- 使用 `tizen-unified-toolchain_20261214.135307`。按其 `build.xml` 或对应关系，配上相应的 `tizen-base-toolchain` 快照。
- **立即把构建所需的全部 RPM 只读下载到本地仓库，并记录 SHA**，防止快照再次下架。只下载依赖解析所需的包，以及该快照发布的 `inference-engine-tflite` RPM。
- 后续构建都从本地仓库取，不再访问远端。做法与 D-13a 相同。

## 第 3 步：Baseline 构建（1 次）

- 不做任何修改，用本地仓库构建。
- 门槛：运行时 DSO 必须与该快照已发布 RPM 中的 ELF 逐字节一致。不一致时，`%build` 开始前的问题允许修 1 次环境；仍然不一致就报告差异所在，然后停止。
- 记录 execve 中的链接器身份和哈希。

## 第 4 步：Candidate 构建（1 次）

- 只改 spec：仅对这个 DSO 的最终链接，加上"匿名 version script + `-Wl,--undefined-version`"。
- 白名单 = 第 1 步的 `dlsym` 名字 + G-2 预检的保留集合（D-2/D-11/D-13 规则），再加上第 1 步发现的构建期使用者所需的名字。
- 单变量 argv 审计：与 Baseline 相比，只有这个 DSO 的链接多出 map 参数。失败就记为 FAIL 并停止。

## 第 5 步：验证

1. **体积 A/B**：ELF、各节（单独列出 `.dynsym`、`.dynstr`、`.gnu.hash`、`.text`、`.rodata`）和 RPM，表格格式同 D-13a。
2. **ABI**：SONAME、`DT_NEEDED`、version 需求、RPM Provides/Requires 按严格口径报告；如有依赖减少，另给分析，同 D-12 第 6 步。
3. **符号解析**：
   - 本库的强未定义符号 100% 能解析；
   - interface 库 `dlsym` 的所有名字，在 Candidate 中都能找到并且是全局的。
4. **QEMU 8.2.2**（D-12 已校验的私有二进制）：
   - 自写一个最小程序：两边分别用 `RTLD_NOW` 去 `dlopen` 本库，再 `dlsym` 并调用入口 `EngineCommonInit`/`EngineCommonDestroy`。必须两边都成功，且输出一致。
   - 如果镜像或源码中有现成的测试模型（`.tflite`），通过后端接口加载并跑一次推理，比较两边的输出。没有就写 NOT_TESTED，不要自己造模型。
   - 再测一个共存场景：同一进程里先加载 NNStreamer TFLite 插件、再加载本库（以及反过来），两种顺序都必须成功。

## 输出与约束

- 结果写入 `experiments/dynsym_rollout_g3_2026_12_17/REPORT.md`，附 CSV 和脚本。
- 只提交清单、SHA 和摘要，不提交 RPM 或 ELF 本体。
- 每完成一步就提交并推送一次。
- 需要管理员权限时，提示用户在终端输入密码；不保存、不记录密码，不绕过 GBS 隔离。
- 只允许从 download.tizen.org 公开快照只读下载第 2 步所需的 RPM 和元数据；从公开 Git 或 SRPM 只读获取第 1 步所需的源码。记录全部 URL 和 SHA。
- 不连接设备；不启动 QuickBuild；不提交 Gerrit 或上游；不上传任何内容；不读写 Orderfile 的目录和锁。
- 不修改 HQ 汇报、周报、矩阵和研究总结。

## G-3b 推理 A/B：两边都加同一个测试用修复（2026-12-17，回应 15ff9bc）

**PM 审核结论。**
- G-3 的体积结果采信：ELF −1,185,404 B（−14.38%），运行时 RPM −190,496 B（−8.37%），`.dynstr` −794,347 B。
- 严格 ABI PASS，比 gRPC 更干净，没有依赖减少。强未定义符号 100% 能解析。入口调用和两种共存加载顺序 PASS。
- 推理两边都 FAIL，原因与本改动无关：TFLite 是 FlatBuffer 格式，偏移 0–3 是根表偏移量，`TFL3` 文件标识本来就在偏移 4–7；后端 `Load` 却在偏移 0–3 检查。这看起来是组件已发布版本本身的缺陷，所有标准 `.tflite` 文件都会被拒绝。PM 会把它作为组件问题交给用户转给 owner。

**决定。** 为了验证"隐藏符号后推理结果不变"，两边都加同一个只用于测试的一行修复（检查偏移 4–7），各构建 1 次，然后比较推理输出。这两次构建不替代 G-3 的结论，只用来做推理等价性验证；结果中要和 G-3 分开记录。

1. 在报告中引用 `src/inference_engine_tflite.cpp` 中检查 `TFL3` 的原始代码行（文件、行号、代码），以及 TFLite FlatBuffer 文件标识的位置依据（schema 或 flatbuffers 头文件中的定义）。
2. 修复补丁只改这一处检查，两边使用同一个补丁文件（记录 SHA）。B' = Baseline 加修复，C' = Candidate 加修复；输入用 G-3 冻结的本地仓库，B' 和 C' 各构建 1 次。单变量审计：B' 和 C' 之间只差 map 参数。
3. 推理：用 G-3 选的同一个现成 Conformer 模型，不改模型。如果模型需要特定输入，用确定性输入（全零或固定种子），两边相同。在 backend-only、backend-first、filter-first 三种场景下，比较 B' 和 C' 的输出张量，要求逐字节一致；同一边重复跑 2 次，确认输出本身是确定的。输出不确定时，改为报告最大绝对误差，并写明原因。
4. 补丁另存为 `experiments/dynsym_rollout_g3_2026_12_17/test-only-tfl3-offset.patch`，在报告中注明"仅用于测试，不是本项目的交付"。
5. 遵守 `pm/CODEX_TOKEN_RULES.md`；其余约束同本任务书。
