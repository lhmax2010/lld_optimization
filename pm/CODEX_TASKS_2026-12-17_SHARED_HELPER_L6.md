# Codex 任务书：gRPC D-13a 收尾 + 共享 helper Clang 选项完整回归（L6）

日期：2026-12-17。Codex 线：[LLVM/LLD 线]。只用主机，不连接设备，不做 GBS 构建。遵守 `pm/CODEX_TOKEN_RULES.md`。

## PM 对 D-13a 的审核结论（74cef5e）

PM 用 `d13a-elf-ab.csv` 逐行复算了 23 个 ELF 的合计（24,201,620 → 15,535,468 B），以及 `.dynstr`、`.text`、`.rodata`、`.dynsym` 的差值，与报告一致。

- **gRPC 动态符号裁剪方案判为有效**，验证范围限于主机构建和 QEMU 回环：
  - 23 个 ELF −8,666,152 B（−35.8%）；运行时 RPM −1,585,476 B（−30.7%）；
  - 回环 PASS，重复注册 0 条；
  - 镜像内唯一的使用者是 `aurum-bootstrap`；23 个库加这个使用者，强未定义符号 100% 能解析。
- **PM 接受依赖减少。**
  - `libgrpc_authorization_provider` 去掉 `libz.so.1`：已证明它不从 zlib 导入任何符号。
  - 运行时 RPM 的 `Requires` 去掉 `GLIBCXX_3.4.26`：要求变少，不是变多。
  - 接受的前提：4 个库的 version 需求变化**只有删除、没有新增**。这一点由本任务第 0 步核实。
- **剩余风险，在报告中照实写明：**
  - 11,911 个多处定义的函数被隐藏，跨 DSO 比较函数地址的语义可能改变；
  - 回环没有加载 `libgrpc_authorization_provider`，去掉 zlib 这条依赖只有静态证据；
  - 没有真机验证。

## 第 0 步：gRPC version 需求差异（不构建，一个脚本）

- 对 version 记录不同的 4 个库（`libgpr`、`libgrpc`、`libgrpc_authorization_provider`、`libgrpc_unsecure`），用已保存的 Baseline 和 D-13a ELF，列出 `.gnu.version_r` 中每条（文件名, 版本名）的新增和删除。
- 门槛：新增为 0 → PASS；有新增 → FAIL，并列出新增项，停止第 0 步。
- 结果追加到 `GBS_AB.md`，新增一节 "D-13a stage 4"。

## 第 1 步：补齐 Driver 测试环境，跑完整 Driver 套件

- **背景。** C1/L5 的 `clang/test/Driver` 在两边都有同样的 36 个失败：35 个是缺少辅助可执行文件（exit 127），1 个是 HIP 测试缺少 `clang-offload-bundler`。
- **补齐工具。** 从 `driver-comparison.json` 的 36 个失败名，归纳出缺失的可执行文件清单。在同一个本地 LLVM 22.1.8 构建树（源码 `d690b3a`）中，只用 ninja 构建这些目标。只用本地源码，不下载。这一步算环境修复，最多 1 轮。
- **两边各跑一次完整的 `clang/test/Driver`**，配置相同：
  - Baseline：未打补丁的 Clang；
  - Candidate：打了 L5 补丁的 Clang。
- **门槛：**
  - Candidate 的失败集合必须是 Baseline 失败集合的子集，新增失败为 0；
  - 目标是两边都 0 失败。仍有失败时，逐个写明根因，并证明与本选项无关。

## 第 2 步：边界条件矩阵（只用 `-###`，不链接）

- 用 Candidate Clang 的 `-###` 输出，对下表每个组合检查最终链接命令行：
  - 目标：`armv7l-tizen-linux-gnueabi`、Thumb（`-mthumb`）、`aarch64-linux-gnu`、`x86_64-linux-gnu`；
  - 驱动：`clang` 和 `clang++`；
  - 每个组合都分"加 `-fshared-libgcc-helpers`"和"不加"两种。
- 与选项交叉的条件：
  - 默认；`-shared`；`-static`；`-static-pie`；`-static-libgcc`；`-shared-libgcc`；`-nostdlib`；`-nodefaultlibs`；`--rtlib=compiler-rt`；
  - 用户显式 `-lgcc`；`-Wl,-lgcc`；`-Wl,-Bstatic`；`-Wl,--as-needed`；
  - 选项后再加 `-fno-shared-libgcc-helpers`。
- **期望：**
  - 只有"ARM/Thumb、动态链接、使用 libgcc、未被关闭"时，在第一个由驱动生成的 `-lgcc` 前恰好插入一次 `--push-state --as-needed -lgcc_s --pop-state`；
  - 其他所有组合，与不加选项时的命令行逐 token 相同。
- 结果写成表。任何一行不符合，都记为 FAIL 并给出原因。允许修改补丁 1 次，形成 L6 补丁；修改后重跑第 1、2 步和 focused lit。
- 补丁有修改时，把完整补丁另存为 `patches/08c-clang-fshared-libgcc-helpers-l6.patch`，并在 `patches/README.md` 中注明它替代 08b。

## 第 3 步：真实链接命令回放（只用 `-###`，不链接）

- 输入：
  - GStreamer D6b 的 157 个 ELF 已保存的最终驱动链接 argv（C 链接）；
  - gRPC D-13a 的 24 个 DSO 和可执行文件的驱动链接 argv（C++ 链接）。
- 对每条命令：
  - 不加选项时，`-###` 输出必须与保存的 LLD argv 逐 token 相同；
  - 加选项后，必须恰好多出 4 个 token，插在第一个由驱动生成的 `-lgcc` 之前；或者按第 2 步的规则不插入，并写明原因。
- 报告 PASS 数和 FAIL 数；FAIL 逐条列出。

## 输出与约束

- 第 1–3 步追加到 `experiments/clang_shared_libgcc_option_2026_12_10/REPORT.md`，新增 "L6" 一节。
- 原始日志留在本地，只提交摘要、表格和 SHA。
- 每完成一步就提交并推送一次。
- 不修改 HQ 汇报、周报、矩阵和研究总结。
- 不连接设备；不做 GBS 或 QuickBuild 构建；不提交 Gerrit 或上游；不下载、不上传任何内容；不读写 Orderfile 的目录和锁。
- 本地 Clang 构建等待时，用一条阻塞命令等到结束，不反复检查。
