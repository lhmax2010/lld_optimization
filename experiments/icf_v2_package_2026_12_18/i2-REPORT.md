# I‑2 · Tizen LLVM 22.1.8 Safe ICF 补丁集

## 补丁与源码等价

从 I‑1b 使用的 `llvm-22.1.8-1.8.src.rpm` 源码归档恢复干净副本，并按原 spec 顺序重放 4 个官方打包补丁。按 03 → 04 → 04a → 05 → 05a → 05b，六个补丁各自先通过 `git apply --check`，再用 `git apply` 应用。04a 与 I‑1b 前置补丁逐字节相同。05a 仅显式转换 extab 签名的 `r_offset`。`ICF.cpp` 相对 I‑1b L2 唯一变化为这处转换，`Driver.cpp` 和完整的 `lld/test` 目录逐字节相同。[应用记录](i2-patch-application.tsv) · [源码等价记录](i2-source-gate.json) · [使用顺序](../../patches/README.md)

增量编译沿用 I‑1b 的宿主 Clang 和 Ninja 构建树。完整性核验后只更新 `ICF.cpp`，并恢复打包源码的 `lld/ELF/CMakeLists.txt`，清除 I‑1b 的临时诊断覆盖。编译前审查 Ninja 的 LLD 命令，确认没有 `-Wno-error`；核验限定 ELF 的 `ICF.cpp`。原 I‑1b L2 链接器、Dali 产物和构建证据留存。[宿主编译命令核验](i2-compile-gate.json)

## 宿主编译、回归与重放

**编译 PASS。** 宿主 Clang 构建的静态 LLD 22.1.8 SHA-256 为 `09c2918f339e3ac7cebb55841cdba521ed4401d4339a1937e0e665543d4e6e34`，与 I‑1b L2 链接器相同。[构建与回归摘要](i2-build-summary.json) · [I‑1b L2 身份](i1b-host-linkers.json)

**完整 `check-lld` FAIL。** 共发现 3,184 项，2,557 通过、2 失败、625 项受构建特性限制为 Unsupported。失败项为 `arm-bl-v6.s` 和 `arm-thunk-multipass-plt.s`。定向复跑保留测试源码和全部原始 FileCheck 断言，两项在原版 L0 上通过，在 I‑2 默认模式下因 03 触发文本节折叠、改变测试预期布局而失败，在 I‑2 的 `--icf=none` 诊断对照下通过。完整套件的失败计数仍为 2。[定向对照](i2-lit-diagnostics.json)

**Dali 重放 PASS。** 复用 I‑1b 中已经通过 L0 字节等价门槛的 14 条最终链接，输出逐字节匹配 I‑1b L2 **14/14**。显式转换在该固定输入集合上未改变任何输出。诊断对照的 ICF 设置没有用于 Dali 重放。[汇总](i2-replay-summary.json) · [逐 ELF SHA-256](i2-replay.csv)

## LLVM main 只读检查

06 未包含代码入口的两个零值检查。07 补入隐式 addend 检查，代码入口分支仍缺 `d->value == 0`，且 extab 签名的初始化仍有相同的 64 位到 32 位隐式窄化。此前主线的 GCC 回归成绩不变。[依据与行号](i2-mainline.md)

**总体 FAIL。** 补丁集可独立应用并由宿主 Clang 直接编译，14 条 Dali 链接保持不变。默认 Safe ICF 下的完整套件未通过零失败门槛。
