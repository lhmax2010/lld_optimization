# W‑1 · Chromium ARMv7l 离线基线

**工具链来源已定位。** `chromium-efl.spec:17、790–791` 从 Source0 解包，`870、1059` 调用 GN/Ninja。`build/config/BUILDCONFIG.gn:284–290` 选择 `tizen_clang_arm`，`tizen_src/build/config/tizen_features.gni:44–49` 令 ARM 使用 `tizen_src/buildtools/llvm-22/bin`。`tizen_src/build/toolchain/tizen/BUILD.gn:22–32、50–65` 直接选其中的 Clang/Clang++ 并用 Clang++ 驱动链接。`build/config/compiler/BUILD.gn:44–54、471–475` 选择 LLD。spec 的解包到构建路径没有现编 LLVM。构建环境导出的系统 `CC/CXX` 不参与这条 GN 编译／最终链接路径。[输入与源文件哈希](w1-inputs.json)

匹配 build ID 与 debuglink 的 **16/16** 个 ELF 显示厂商 `LLD 22.0.0 efe9a8c954`，包括 K‑1 未认出的 EWK。保存的 DWARF 有 73 条同源厂商 Clang producer、0 条 Clang 22.1.8。无 producer 身份的单位和 GN 之外的辅助命令仍无法逐个归因。SRPM 中 x86‑64 分支 `third_party/llvm-build/Release+Asserts/bin` 的预编译 Clang/LLD 报告相同 revision。该副本在产物 .comment 复现同一标记，最小 ARM 静态链接证明 `-z pack-relative-relocs` 生成标准 `DT_RELR/RELRSZ/RELRENT`。ARM 编译器副本的可执行文件 SHA 未核对。[匹配标记](w1-toolchain-markers.json) · [选项验证](w1-linker-probe.json)

## RELR 与重定位目标页

Tizen 的 GN 链接配置没有标准 RELR 开关。通用 `build/config/compiler/BUILD.gn:632–640` 仅为 ChromeOS 设备追加 RELR，`build/config/android/BUILD.gn:101–106` 使用 Android 标签。建议先在 `tizen_src/ewk/efl_integration/BUILD.gn:222–226` 主库链接列表对 Tizen ARM 追加 `ldflags += [ "-Wl,-z,pack-relative-relocs" ]`，并按实际 sysroot 的 glibc 2.40 配对验证。glibc 与 QEMU 证据沿用 11‑25 Phase 3B `REPORT.md:27–28`。

| ELF | 普通 REL 子集 → RELR 字节 | 净表项减少 |
|---|---:|---:|
| libchromium-impl.so | 7,465,472 → 188,264 | 7,277,208 B |
| libv8.so | 232,888 → 7,556 | 225,332 B |
| libnode.so | 204,864 → 5,108 | 199,756 B |
| 15 个 ELF 合计 | 12 个沿用 K‑1 | 7,716,964 B |

以上逐偏移回读通过，未计标签和 ABI 版本节点，也未推算压缩体积。RELR 保留相同的目标写入。[逐库字节](w1-relr.csv)

主库 build ID 与 debuglink CRC32 均一致。PT_LOAD 可写或 GNU_RELRO 范围内，949,927 次写入落在 **1,452 个 4 KiB 页**，其中 1,262 页含 RELRO 写入。静态页数与 G0 单进程实测 1,452 页相同。这个对照只比较总数。

| 主导类别 | 页／占比 | R_ARM_RELATIVE | 有符号索引 |
|---|---:|---:|---:|
| vtable | 744／51.24% | 657,552 | 12,171 |
| typeinfo | 0／0% | 89 | 57 |
| 函数指针表 | 24／1.65% | 15,977 | 161 |
| 字符串指针数组 | 169／11.64% | 72,876 | 0 |
| 其他数据 | 387／26.65% | 123,123 | 24 |
| 无包含符号 | 128／8.82% | 63,567 | 4,209 |

另有 121 条无符号 TLS 动态重定位。指针表以同一有大小符号内至少两条、且类别一致的目标为证据。字符串只认 `.rodata` 中可打印且 NUL 结尾的目标。仅含 vtable／typeinfo 的 **728 页（2,981,888 B、50.14%）** 是相对 vtable 的页数上限。现有 ABI、类型信息及混合表项可能使实际收益更低。[逐页](w1-pages.csv) · [分类汇总](w1-dirty-summary.json)
## 当前杠杆

| 项 | 发布配置及证据 | 主库静态成本或预期 |
|---|---|---|
| ICF | GN 默认 `--icf=all`，compiler/BUILD.gn:218、593–595 | 已合并。额外体积及 EHABI 需单独验证 |
| ThinLTO | 开。日志 1764、1774。编译 `lto_level="z"`，后端 `--lto-O0` 按 compiler/BUILD.gn:127–129、1230–1237、1260–1272 推导 | 编译大小配置和后端级别分别核对 |
| RELR | 关。主库无 DT_RELR | 表项 7,277,208 B |
| 相对 vtable | 关。compiler.gni:154–158 只启 Android ARM64 | 728 页上限。C++ ABI 需闭包验证 |
| unwind | 保留。日志 1787 | exidx 5,334,760 B，extab 103,348 B。保留异常与回溯门槛 |
| Visibility | POSIX hidden，BUILDCONFIG.gn:411–415。主库已有版本脚本，efl_integration/BUILD.gn:220–229 | .dynsym 84,208 B，1,835 条可见定义占 29,360 B。可裁量未测 |
| GC | GN 默认函数／数据分节和 GC。compiler/BUILD.gn:2720–2745 | 已请求。净收益未测 |
| CFI / 加固 | CFI 默认关，sanitizers.gni:59–67。RELRO/NX 默认开，compiler/BUILD.gn:581–588 | 加固独立验收 |
| Bsymbolic / NOW | 无 DT_SYMBOLIC。NOW 已开，动态标记及 compiler/BUILD.gn:586–588 | 不把缺少 DT_SYMBOLIC 当作排除 functions-only |
| libc++ | Tizen 默认不开自带 libc++，c++.gni:17、28。依赖 libstdc++.so.6 | 更换运行库需 ABI 验证 |
| WPD | ARM32 分支未请求 whole-program-vtables，compiler/BUILD.gn:946–966 | ARM32 源码已注明有效性未证。字节 NOT_TESTED |

后续内网先做 **RELR** 单变量重链或复建，核对目标、addend 和 ABI。**相对 vtable** 需要全 C++ ABI 闭包重编，**WPD** 只在 ARM32 有明确可优化调用点时进入小规模试验。设备验证加载、启动、页面 PSS/Private Dirty、实际浏览/媒体及异常回溯。W‑1 未重编 Chromium 或连接设备。
