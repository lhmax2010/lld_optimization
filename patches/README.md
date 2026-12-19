# 周报中各优化方案的补丁

这里汇总了 2026-12-11 周报"优化方案说明"中提到的全部补丁和改动，按方案编号排列。这些文件都是从 `experiments/` 下各实验目录复制过来的副本，原件仍保留在原实验目录中；作者邮箱已替换为 `[email-redacted]`。研究阶段这些补丁都暂不提交正式评审。

| 文件 | 方案 | 适用的基线 | 说明 | 原件位置 |
|---|---|---|---|---|
| `01-guarded-relr-sandbox-3bf2e511.patch` | Guarded RELR | Tizen LLVM `sandbox/liushanshan/lld` | 原始提交 `3bf2e511`："lld: default to RELR for compatible ARM DSOs" | `experiments/overnight_2026_12_08/task_d/` |
| `02-guarded-relr-tizen_base-d690b3a.patch` | Guarded RELR | 正式 `tizen_base` HEAD `d690b3a` | 移植到正式分支的版本，`check-lld` 2,557 项 0 失败 | `experiments/comprehensive_delivery_batch_01/task_a_relr/` |
| `03-safe-icf-default-96bcbbe6.patch` | Safe ICF | Tizen LLVM sandbox，父提交 `2c661e1c` | 提交 `96bcbbe6`：符合条件的 ARM ELF 链接默认启用 `--icf=safe`（`Driver.cpp` 11 行，另加 1 个 lit 测试）；用 `git format-patch` 从本地仓库导出 | 本地 Tizen LLVM 仓库 |
| `03a-tizen-default-icf-pin-layout-tests.patch` | ARM 布局 lit 测试 | 在 03 之上 | 两个 branch/thunk 测试显式保留填充节布局 | `experiments/icf_v2_package_2026_12_18/` |
| `04-ehabi-icf-correctness.patch` | ICF 正确性修复 | 在 03 之上（`ICF.cpp` 与父提交相同） | 引用 `.ARM.extab` 的函数一律不合并 | `experiments/ehabi_icf_fix/` |
| `04a-ehabi-icf-exidx-prerequisite.patch` | ARM exidx 前置检查 | 在 04 之上 | 核对代码符号值和第一个 `R_ARM_PREL31` 隐式 addend 都为零 | `experiments/icf_v2_package_2026_12_18/` |
| `05-ehabi-icf-v2.patch` | EHABI 感知 ICF v2 | 在 04a 之上 | 逐字节比较 extab 内容及其重定位，完全相同才合并 | `experiments/ehabi_icf_v2_2026_12_11/` |
| `05a-ehabi-icf-v2-narrowing-fix.patch` | 宿主 Clang 编译兼容性 | 在 05 之上 | 显式转换 `r_offset` 为 `uint32_t` | `experiments/icf_v2_package_2026_12_18/` |
| `05b-ehabi-icf-v2-negative-lit.patch` | ICF v2 测试 | 在 05a 之上 | 新增负例 lit 测试 | `experiments/ehabi_icf_v2_2026_12_11/` |
| `06-ehabi-icf-correctness-llvm-main.patch` | ICF 正确性修复（主线版） | LLVM main `3acf22533a7a` | 04 移植到上游主线 | `experiments/ehabi_icf_upstream_check_2026_12_11/` |
| `07-ehabi-icf-v2-llvm-main.patch` | ICF v2（主线版） | 在 06 之上 | 05 移植到上游主线；06 + 07 回归 2,648 项 0 失败 | 同上 |
| `08-clang-fshared-libgcc-helpers.patch` | 共享运行库 helper | Clang 22.1.8 | 初版 Clang 驱动选项 `-fshared-libgcc-helpers` | `experiments/clang_shared_libgcc_option_2026_12_10/` |
| `08b-clang-fshared-libgcc-helpers-l5.patch` | 共享运行库 helper | Clang 22.1.8 | **完整的更新版，替代 08**：修复了用户显式写 `-lgcc` 时选项不生效的问题 | 同上 |
| `08c-clang-fshared-libgcc-helpers-l6.patch` | 共享运行库 helper | Clang 22.1.8 `d690b3a` | **完整更新版，替代 08b**。库搜索为静态时跳过共享 helper。 | `experiments/clang_shared_libgcc_option_2026_12_10/` |
| `09-gstreamer-shared-helpers-spec.diff` | 共享运行库 helper（包级验证） | GStreamer 1.24.11 spec | 研究阶段的等效做法：在 LDFLAGS 中加 `-L`，指向私有链接脚本 | `experiments/shared_runtime_helpers_2026_12_10/` |
| `10-gstreamer-c-no-exceptions-spec.diff` | unwind 表缩减 | GStreamer 1.24.11 spec | 给 C 代码的 CFLAGS 追加 `-fno-exceptions` | `experiments/gstreamer_no_c_exceptions_2026_12_11/` |
| `11-kernel-kdbus-remove-ld-override-1c26a478.patch` | Kernel 适配 LLD | `platform/kernel/linux-tizen-modules-source` | 提交 `1c26a478`：删除 `kernel/Makefile` 中的 `LD = ${CROSS_COMPILE}ld`；已进入 QB `20261125.130358` | LLD-Image-Verify：`kernel-result/history/phase10_kdbus_sandbox/evidence/` |
| `12-dynsym-grpc-spec.diff` | 动态导出裁剪 | `grpc-1.76.0-0` | D-13a 匿名 version script；`Source4` 使用该轮已核验 map | `experiments/grpc_dynsym_preflight_2026_12_11/` |
| `13-dynsym-inference-engine-tflite-spec.diff` | 动态导出裁剪 | `inference-engine-tflite-0.0.9-0` | G-3 仅向后端 CMake 目标注入版本脚本；保持生产实验原有 TFL3 检查 | `experiments/dynsym_rollout_g3_2026_12_17/` |
| `14-dynsym-nnfw-spec.diff` | 动态导出裁剪 | `nnfw-1.28.0-1` | G-4 仅 cpu、ruy、train 三个后端 | `experiments/dynsym_rollout_g4_2026_12_17/` |
| `15-dynsym-webapi-plugins-spec.diff` | 动态导出裁剪 | `webapi-plugins-2.92-0`，common profile | G-6 在 GYP 生成后限定 40 个叶子链接 | `experiments/dynsym_rollout_g6_2026_12_17/` |
| `16-dynsym-nnstreamer-spec.diff` | 动态导出裁剪 | `nnstreamer-2.7.0-0` | G-9 只改 Meson 生成的 TFLite filter 链接边 | `experiments/dynsym_rollout_g9_2026_12_18/` |

12–16 为已执行 Candidate 的原样 spec 改动。导出的 46 份 [map 和校验清单](dynsym-maps/SHA256SUMS) 与对应构建中的内容逐字节一致。[输入清单](dynsym-maps/inputs.csv) 记录原 SRPM URL 与 SHA、两侧 spec SHA 和 diff SHA。

用 [dynsym 白名单重放工具](../tools/dynsym_allowlist/README.md) 从冻结输入重建这 46 份 map。

从相应 SRPM 导入原始 spec 到 `packaging/`，核实其 SHA 后用 `git apply --unidiff-zero <spec.diff>`。gRPC 还需把 `dynsym-maps/grpc/d10-allowlist.map` 作为 `packaging/d10-allowlist.map` 提供给 Source4。其余四个 spec 在构建中生成所需 map，附带的副本用于对账。验证和推广状态以各原始报告为准。

**ARM 硬件除法没有补丁文件。** 它只是在编译选项中追加 `-mhwdiv=thumb`，其余参数（`-march=armv7-a -mtune=cortex-a8 -mfpu=neon -mfloat-abi=softfp`）不变。做法和验证见 `experiments/gstreamer_hwdiv_component/REPORT.md`。

**应用顺序：**
- **Tizen LLVM**：03 → 03a → 04 → 04a → 05 → 05a → 05b。03a 为依赖填充布局的测试固定 ICF 模式。04a 补齐 05 所需的 exidx 起始地址检查，05a 让宿主 Clang 直接编译 v2。RELR 在正式分支上用 02。
- **LLVM 主线**：06 → 07。
- **Clang**：只用 08c。
