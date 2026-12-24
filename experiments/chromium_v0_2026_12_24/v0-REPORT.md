# V-0 · Chromium ARM32 relative vtables

**结论：只有换整组开关 (A) 才可行。** 厂商工具链能生成并运行使用相对 vtable 的 ARM32 程序，但现有系统 libstdc++ 的虚调用槽仍是绝对指针。A 是内网试编候选，完整 Chromium 构建和运行时验证为 NOT_TESTED。

## 最小 GN 配置

| 开关 | Tizen ARM32 条件及试编入口 |
|---|---|
| `use_relative_vtables_abi=true` | 默认仅 Android ARM64、自带 libc++、非 component build 开启。保持 `is_component_build=false is_cfi=false`。在 `tizen_src/build/gn_chromiumefl.sh:379–387` 传入的额外 GN args 设置，`build/config/compiler/compiler.gni:154–173` 定义默认值及 CFI 断言，`build/config/compiler/BUILD.gn:804–806` 传播到 C++ 编译和链接。 |
| `use_custom_libcxx=true` | 同一 GN 入口覆盖 Tizen 的默认关闭值。目标构建用此值，宿主工具链还会考虑 `use_custom_libcxx_for_host`。非 component 默认静态链接。`build/config/c++/c++.gni:17–28,54–64,137–170`。 |
| `use_system_icu=false icu_use_data_file=true` | 在 `chromium-efl.spec:200–203,935–939` 加试验分支。Tizen ≥100 或 `_use_system_icu=1` 默认用系统库，emulator 除外。GN 默认 false，脚本据此选择 system deps、是否运行 `replace_icu` 及是否带 data file。`tizen_src/build/config/tizen_features.gni:38`，`tizen_src/build/gn_chromiumefl.sh:77–82,248–255`。 |

拆分 Node/V8 要求系统 ICU（`chromium-efl.spec:126–129,210–211,1030`）。首轮隔离试编可设 `_disable_node_v8_component=1`。若需保留 15 个 ELF 的范围，需要 owner 把拆分目标迁到同一 C++/ICU ABI。自带 libc++/libc++abi 的 GN 规则走通用 C++ config，允许在 ARM32 请求相对模式，且库自身使用 RTTI 和异常（`buildtools/third_party/libc++/BUILD.gn:604–614`，`buildtools/third_party/libc++abi/BUILD.gn:76–89`）。本地只保留构建规则，实际打包源在该模式下能否完整编译为 NOT_TESTED。

## ARM32 探针与现有 ABI

用 W-1 厂商 Clang/LLD `efe9a8c954`，`armv7l-tizen-linux-gnueabi`、Thumb-2、NEON、softfp（`tizen_src/build/config/tizen/BUILD.gn:24–50`，`build/config/arm.gni:37–39,80–99`，`tizen_src/build/gn_chromiumefl.sh:173`，spec `886–888`）。开发头文件来自 Base 20261214.053108，运行库来自 K-1 镜像。[输入 URL 和 SHA](v0-inputs.json) · [探针证据](v0-probe-summary.json)。

- **(a) PASS。** 基类、分派和派生实例跨三个 TU 及一个 DSO 边界。两版在 QEMU 5.2 + 镜像 loader 上均返回成功。vtable 从 `.data.rel.ro` 移到 `.rodata`。直接写入 vtable 的重定位 **4→0**。DSO 动态重定位从 2 ABS32 变为 2 JUMP_SLOT，PIE 从 2 RELATIVE + 1 ABS32 + 1 JUMP_SLOT 变为 2 JUMP_SLOT，合计 **6→4**。
- **(b) ABI FAIL。** 同快照 `libstdc++-devel 14.2.0-1.7` 头文件下，两版都能编译并通过 `-z defs` 链接（动态重定位 **27→26**，vtable **15→0**）。相对版对 `sgetc()` 的 `underflow` 槽使用 `llvm.load.relative.i32(vptr, 36)`。现有 libstdc++ 的该槽 `0x198520` 是指向 `underflow@@GLIBCXX_3.4` 的 `R_ARM_ABS32` 绝对地址。两边的槽解释静默不兼容。混合 ABI 执行为 NOT_TESTED。

| ELF | libstdc++/CXXABI 导入 ZTV/ZTI | ICU | 其他 | 导出 ZTV/ZTI | K-1 包外静态使用者 |
|---|---:|---:|---:|---:|---:|
| libchromium-impl.so | 12/1 | 2/0 | 0/0 | 0/0 | 0 |
| libv8.so | 6/0 | 4/0 | 0/0 | 191/0 | 0 |
| libnode.so | 0/0 | 0/0 | 0/0 | 0/0 | 0 |

[ABI 清单](v0-boundaries.json)记录匹配的 build ID 和 debuglink CRC。主库证实至少 **1 类 / 1 页**，即 TFLite `membuf` 继承 `std::basic_streambuf`。调试信息只保留两个结构 DIE，未覆盖完整继承树。静态消费者检查限于 K-1 的符号导入和 DT_NEEDED 闭包。Chromium 默认 `-fno-rtti`（`build/config/BUILDCONFIG.gn:377`，`build/config/compiler/BUILD.gn:2506–2510`），但部分目标启用 RTTI。探针的相对 vtable 使用 RTTI proxy，`_ZTI6Buffer` 内仍有指向 `__si_class_type_info` vtable 的绝对字段。RTTI 对象写入仍须保留在估算中。

## 页数与迁移成本

- **A 上界 728 / 1,452 页（2,981,888 B，50.14%）**。W-1 的 728 个候选页全为 vtable 目标，均无 typeinfo 对象写入，扣减后仍为 728；混合页未计。重链可能改变布局并引入 GOT/PLT 或 RTTI proxy 写入。实际释放页和 PSS 未测。[复算](v0-page-bounds.json)
- **B 不兼容**。保留这两套系统 C++ ABI 时，全局切换会改变跨库对象的虚调用约定，因此无可验证的 B 页数上界。
- **新增字节**：默认静态按需抽取 libc++/libc++abi，不能将归档体积乘以 15。非默认共享 DSO 路线需 `libcxx_is_shared=true libcxx_abi_unstable=false`。两路线增量均为 NOT_TESTED。内置 ICU 代码和 `third_party/icu/common/icudtl.dat` 字节均为 NOT_TESTED，W-1 保留了选择规则（`third_party/icu/BUILD.gn:440–495`），未保留数据文件。移除直接 `libstdc++.so.6` 依赖及映射收益为 NOT_TESTED，其他 DSO 的传递依赖也可能保留它。
- 内网构建需核对实际库形态、全部最终链接、跨 DSO 虚调用/RTTI/异常、ICU 数据与 Node/V8 ABI。设备上再验证 Web 场景的映射、Private Dirty/PSS、加载 CPU 和缺页。
