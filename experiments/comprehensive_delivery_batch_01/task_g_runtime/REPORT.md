# Task G — ARMv7l LLVM Runtime capability audit

**结论：已确认当前 headed ARMv7l 镜像与匹配 GStreamer 构建根实际使用 GCC `libgcc_s`，并安装独立 `platform/upstream/libunwind`；未见 LLVM compiler-rt 或 LLVM libunwind 作为镜像包的证据。LLVM Runtime 替换、统一与内存/性能收益均 UNKNOWN，当前不改变默认运行库。** 本轮仅用已保存镜像清单、DT_NEEDED 索引、GBS 日志及库文件，未替换系统库或全量重建。

| 证据范围 | 实际结果 | 限制 |
|---|---|---|
| Baseline 1247737 headed ARMv7l 包清单 | `libgcc.armv7l 14.2.0-1.13`、`libstdc++.armv7l 14.2.0-1.13`、`libunwind.armv7l 1.6.2-1.1` 已安装；清单中无名为 `compiler-rt` / `llvm-libunwind` 的包。`libunwind` VCS 为 `platform/upstream/libunwind#d8307987...`。 | 包名缺席不证明某些 builtins 未被静态嵌入，也不证明官方仓库没有开发包。 |
| 已保存 2,838 ELF 的 DT_NEEDED 索引 | 2,352 ELF / 790 个包条目直接需要 `libgcc_s.so.1`；`libunwind-arm.so.8` 仅 2 个直接需要者；`libunwind.so.8` 直接需要者为 0。 | 只是静态直接依赖，不计算 `dlopen`、运行时驻留或去重内存。 |
| GStreamer 匹配 GBS root | 官方 Base `20261203.022926` 构建根实际安装 `libgcc 14.2.0-1.13`、`libunwind 1.6.2-1.1`；Meson 因 feature 禁用跳过 GStreamer 的 libunwind 可选依赖。 | 409 包闭包仅属于 GStreamer，不代表全镜像构建条件。 |
| 已保存的 ARM ELF | `libgcc_s.so.1` 为 ELF32 ARM EABI5；动态导出含 `__aeabi_idiv`、`__aeabi_uidivmod`、`__aeabi_f2lz` 的 `GCC_3.5` 版本。 | 只核查了关键符号，非 compiler-rt builtins 全集对照。 |
| Clang 实际最终链接 | HarfBuzz subset 的 LLD argv 使用 `-lgcc --as-needed -lgcc_s`；Task D 的诊断重链证明 ThinLTO 后两个 helper 最终绑定到 `libgcc_s`。 | Clang/LLD 作为编译和链接工具，不表示默认 `--rtlib=compiler-rt`。 |

## 适配边界

`libgcc_s.so.1` 的 `GCC_3.5` 符号版本是已发布 ELF 的动态 ABI；ABI 兼容不能由同名 builtins 的实现替代自动保证。任何 LLVM compiler-rt builtins 方案都要逐项核对 ARM EABI helper（除法、浮点转换等）、`softfp` 调用约定、Thumb-2 指令基线、symbol version、弱符号与归档提取顺序。异常路径还要核对 EHABI `.ARM.exidx/.ARM.extab`、C++ personality、跨 DSO unwind、`libstdc++`/loader/SDK 插件互操作。当前没有这套闭包证据。

潜在价值仅是**待测方向**：若 compiler-rt 和 LLVM libunwind 能覆盖现有 ABI，可能减少重复 runtime 代码或特定依赖；也可能新增动态依赖、增加包体积或改变异常性能。2,352 个 `libgcc_s` 直接依赖者说明替换影响面大，不是预期收益量。

## 最小下一步

先在一个非关键组件的私有单包 A/B 中，用相同 Clang、源码、依赖与优化等级，只改变所选 runtime；比较符号版本/DT_NEEDED、归档成员、softfp/EHABI、C++ 跨 DSO throw/catch、插件加载、体积和真实 ARM CPU/内存。若无法提供等价的 `GCC_3.5`/异常 ABI 合同，停止替换；不修改平台全局 Clang runtime 配置。优先用 Task D 已验证的 HarfBuzz subset 作为依赖变化诊断案例，而非立即切换其 runtime。

原始来源：`../../quickbuild_image_validation/matched_baseline_1247737/raw/baseline-images_tizen-headed-armv7l.packages`、`../../thinlto_image_candidate_2026_12_08/raw/needed-index.json.gz`、`../../thinlto_gstreamer_product/logs/baseline-build.log` 和 Task D 报告。
