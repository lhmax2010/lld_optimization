# Codex 任务书：动态符号裁剪第三个包 nnfw 后端插件构建 A/B（G-4）

日期：2026-12-17。Codex 线：[LLVM/LLD 线]。主机 GBS 构建加 QEMU 验证，不连接设备。遵守 `pm/CODEX_TOKEN_RULES.md`。

## PM 对 G-3b 的审核结论（389386d、724912b、7391ed3）

PM 已核对 `g3b-inference-trials.csv`：12 次运行全部得到同一个输出张量，SHA 为 `0912d02c…e412`，大小 20,656 B；测试补丁的 SHA 与报告一致。

- **`inference-engine-tflite` 的动态符号裁剪判为有效。** 验证范围是主机构建和 QEMU，未上真机。
  - ELF −14.38%，运行时 RPM −8.37%，严格 ABI PASS；
  - 两边加上同样的测试补丁后，三种加载场景下推理输出逐字节一致。
- **组件缺陷**：`src/inference_engine_tflite.cpp:139` 在偏移 0–3 检查 `TFL3`，而依据 `flatbuffers/buffer.h:160–164`，文件标识应在偏移 4–7。这条由用户转给组件 owner。
- **方法已在两个包上成立**（gRPC 和 TFLite 后端）。下一步继续推广，优先选"由 `dlopen` 加载、只靠工厂函数入口"的插件，这类插件的使用者闭包最小。

## 选择 nnfw 的理由

- G-2 中排第 3，代理值 2,255,713 B，用 CMake 构建。快照 `20261214.135307` 中的源码 NEVR 和 VCS 与 Baseline 匹配。
- `/usr/lib/nnfw/backend/` 下的三个后端，`libbackend_cpu.so`、`libbackend_ruy.so`、`libbackend_train.so`，是由 onert 核心库按名字 `dlopen` 的插件，与 TFLite 后端的结构相同。
- **本轮只裁剪这 3 个后端 DSO。** `libonert_core.so` 等核心库和公开 API 库保持不变，因为它们有 `nnfw-devel` 和 `nnfw-plugin-devel` 这两个 SDK，第三方后端会链接它们，ABI 风险大，以后再议。
- 备选 `nnstreamer-tensorflow2-lite` 暂不做：它的源码包要构建大量插件和 SDK，而且 `pkgconfig(edgetpu)` 在公开元数据中找不到提供者。

## 第 1 步：使用者闭包（只读）

- 从公开源码只读获取 nnfw，使用与快照 `20261214.135307` 相同的 VCS 提交。列出：
  - onert 核心加载后端时用的 `dlopen` 路径或名字是怎样拼出来的，以及 `dlsym` 的全部名字；
  - 三个后端之间，或者后端与核心之间，有没有按符号名的直接链接依赖（`DT_NEEDED` 和导入）；
  - 构建中有没有链接到这三个后端的包内测试程序或工具；
  - 现有链接参数中是否已有 version script 或 visibility 设置。
- 镜像中，三个后端的 `DT_NEEDED` 使用者应为 0；如果不是 0，逐个列出。
- 门槛：`dlsym` 的名字可以全部枚举出来，并且都在白名单里 → PASS。否则 STOP。

## 第 2 步：输入

- 使用与 G-3 相同的快照对：Unified `20261214.135307`，Base `20261214.053108`。
- 复用 G-3 已冻结的本地仓库。nnfw 构建额外需要的 RPM，从这两个快照只读补充下载进本地仓库，并记录 SHA。
- 之后只用本地仓库，不再访问远端。

## 第 3 步：Baseline 构建（1 次）

- 不做修改。
- 门槛：三个后端 DSO，以及包内其他运行时 ELF，必须与快照已发布 RPM 中的 ELF 逐字节一致。`%build` 开始前的问题允许修 1 次环境；仍不一致就报告差异所在，然后停止。

## 第 4 步：Candidate 构建（1 次）

- 只改 spec，**仅对这 3 个后端 DSO 的最终链接**，加上"匿名 version script + `-Wl,--undefined-version`"。每个后端各用一份 map，也可以共用一份，写明即可。
- 白名单 = `dlsym` 的名字 + D-2/D-11/D-13 规则：
  - 镜像中和包内使用者导入的名字；
  - 多处定义的非函数符号；
  - 与包外 DSO（包括 `libonert_core`）同名的非函数符号。
- 单变量 argv 审计：只有这 3 条最终链接多出 map 参数，其他链接全部不变。

## 第 5 步：验证

1. **体积 A/B**：格式同 G-3，按 DSO 逐个列出，再给出合计和运行时 RPM 的变化。
2. **严格 ABI**：同 G-3。三个后端的强未定义符号 100% 能解析；`dlsym` 的全部名字在 Candidate 中都必须是全局的。
3. **QEMU 8.2.2**（D-12 已校验的私有二进制）：
   - 用 nnfw 的公开 API（`nnfw_create_session`、`nnfw_load_model_from_file`、`nnfw_set_available_backends`、`nnfw_prepare`、`nnfw_run`），在镜像或源码中找一个现成模型，分别指定后端 `cpu` 和 `ruy` 跑推理。输入为全零或固定种子。两边输出必须逐字节一致，同一边重复 2 次以确认输出是确定的。
   - `train` 后端：如果有现成的训练示例或模型，跑一个 step，比较两边结果；没有就只做加载和工厂函数调用，并写明 NOT_TESTED 的部分。
   - 没有可用的现成模型时，写 NOT_TESTED，不要自己造模型。
4. 如果遇到组件自身的缺陷（像 G-3 的 `TFL3` 那样两边都失败），先记录代码位置和依据，然后停止。是否加对称的测试补丁，由 PM 决定。

## 输出与约束

- 结果写入 `experiments/dynsym_rollout_g4_2026_12_17/REPORT.md`，附 CSV 和脚本。
- 只提交清单、SHA 和摘要，不提交 RPM 或 ELF 本体。
- 每完成一步就提交并推送一次。
- 需要管理员权限时，提示用户在终端输入密码；不保存、不记录密码，不绕过 GBS 隔离。
- 只允许从上述两个公开快照只读下载所需的 RPM 和元数据，从公开 Git 或 SRPM 只读获取源码；记录全部 URL 和 SHA。
- 不连接设备；不启动 QuickBuild；不提交 Gerrit 或上游；不上传任何内容；不读写 Orderfile 的目录和锁。
- 不修改 HQ 汇报、周报、矩阵和研究总结。

---

## PM audit of G-4 (2026-12-17) and G-4b

Audited against `size-ab.csv`, `baseline-elf-admission.csv`, `candidate-audit.json`,
`static-verification.json`, `qemu-verification.json` (commit `eff7d5b`).

- Accepted: closure (2 dlsym names), Baseline 7/7 byte-identical to published RPM,
  single-variable argv (only 3 backend links changed), sizes
  (three backends ELF 3,745,064 → 2,240,336 B, −1,504,728 B, −40.18%;
  runtime RPM 1,348,948 → 1,241,716 B, −107,232 B, −7.95%), strict ABI,
  strong-undefined resolution 197/197, 117/117, 196/196, factories global.
- Weakness (PM spec allowed it): CPU/ruy inference used all-zero input on a single
  Conv2D model, so the output is bias-only; CPU and ruy produced the same SHA
  `fa72f470…`. This proves load/bind/prepare/execute, not kernel data paths.
- Train: the only shipped example is rejected by the component
  (`TrainInfoLoader.cc:73–75`, `sparse_categorical_crossentropy`); factory runtime
  NOT_TESTED. Build ships no nnfw test binaries.

### G-4b (no rebuild; reuse G-4 Baseline/Candidate RPMs and QEMU 8.2.2)

1. CPU and ruy: rerun the same model with a fixed-seed non-zero input
   (e.g. seed 20261217, uniform floats in [-1,1], input bytes SHA recorded).
   Gate: the output SHA differs from the zero-input SHA; Baseline == Candidate
   byte-identical per backend; 2 repeats each. CPU vs ruy may differ; record only.
2. Train backend factory: a probe that `dlopen("/usr/lib/nnfw/backend/libbackend_train.so",
   RTLD_NOW|RTLD_LOCAL)` (after loading `libonert_core` as the runtime does), then
   `dlsym` both factory names, calls `onert_backend_create()` and
   `onert_backend_destroy()` once. Both arms, 2 repeats. RTLD_NOW proves the 44
   imports from `libbackend_cpu.so` resolve at runtime. Training step stays BLOCKED
   (component limitation); do not write or modify models.
3. Output: append `g4b-*` files and a G-4b section in `REPORT.md`; one commit.
