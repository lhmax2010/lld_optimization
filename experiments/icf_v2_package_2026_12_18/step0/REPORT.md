# T2 官方 LLD 的 ICF 状态

**03、04、05、05b 均未集成。发布版默认关闭 ICF。** 该源码仍缺少 ARM EHABI 合并保护，显式启用 ICF 的链接仍需留意已知误合并风险。结论适用于 Base `20261214.053108` 的目标和加速 LLD。

| GBS 二进制 | RPM、SRPM、VCS | SHA-256 |
|---|---|---|
| 目标 `/usr/bin/lld` | `llvm-22.1.8-1.7.armv7l`，`llvm-22.1.8-1.7.src.rpm`，`platform/upstream/llvm#67192b4ef0f409fe1853cb4f503f40ac4acebda0` | `f31dd87b1262de96c418cb6cbfb1459279312d59afd79c25af454224044b4342` |
| 加速 `/emul/usr/bin/lld` | `clang-accel-x86_64-armv7l-0.4-1.2`，`qemu-accel-0.4-1.2.src.rpm`，`platform/upstream/qemu-accel#d1efa2a638768b7083a1e6572bdfbba7340df7bf` | `95c7d1dad5a48978671416e329a63ba3140a40818f8cfa30394319c0667d2792` |

目标和加速二进制各自与其 RPM 中的文件 SHA 一致。加速包 spec 的 `qemu-accel-aarch64.spec:367–377,414–429` 选取 host LLD，复制后设置解释器并在需要时调整 RUNPATH。加速 LLD 的 .text、.rodata 与 Base 原生 `llvm-22.1.8-1.8.x86_64` 完全一致。该宿主 RPM 对应 `llvm-22.1.8-1.8.src.rpm`，VCS 与 ARM 源码相同。两个 LLVM SRPM 的源码 tarball 和四个打包补丁均按 SHA 对齐，`llvm.spec:130–133,293–302` 应用顺序相同。四个打包补丁均未触及本表所列源文件或测试。[URL 与 SHA](public-inputs.tsv) · [源码指纹核验](source-audit.json)

| 补丁 | 结论 | 官方源码证据 |
|---|---|---|
| 03 Safe ICF default | ABSENT | `lld/ELF/Driver.cpp:872–878` 没有 ICF 参数时返回 `None`，第 1442 行采用解析值，1989–2000 行的 `setConfigs` 没有 ARM64/ARM32 ICF 默认策略。tarball 无 `lld/test/ELF/tizen-arm-default-icf.s`。 |
| 04 ARM EHABI correctness | ABSENT | `lld/ELF/ICF.cpp:316–332` 的 `equalsConstant` 仅比较候选节本身和它的重定位，478–487 行的 eligibility 路径没有 `ArmExidxSignature`。EHABI 描述及非 ARM 边界 lit 文件均缺省。 |
| 05 EHABI v2 | ABSENT | `lld/ELF/ICF.cpp:316–332` 无 `extabContent/extabRelocs` 比较，`SyntheticSections.cpp:4017–4058` 的 Exidx 合成路径只属于输出布局处理。 |
| 05b negative lit | ABSENT | tarball 无 `lld/test/ELF/arm-icf-ehabi-negative.s` 及两个辅助文件。 `llvm.spec:130–133,293–302` 的四个补丁也未添加这些路径。 |
