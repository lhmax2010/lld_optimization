# Tizen Public ARMv7l ThinLTO 性能候选：包级受控实验

日期：2026-12-08。结论：**HarfBuzz 与 FFmpeg 的本地 RPM A/B 构建和 ThinLTO backend 验证通过；真实 ARM 性能收益为 UNKNOWN。** HarfBuzz 值得进入设备性能 pilot，但 `libharfbuzz-subset` 新增 `libgcc_s.so.1` 依赖需要目标环境确认。FFmpeg 只有在设备性能收益足以抵消体积回退时才值得继续。两包均未达到镜像级 QuickBuild 准入，因为现有复用构建根与官方 2026-12-03 Toolchain 快照的 RPM release 不一致。

## 快照、来源与筛选

用户给出的 Public `latest` 在调查时已指向 2026-12-07；本轮锁定已经发布的 [Unified Toolchain `20261203.094314`](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261203.094314/)。其 `build.xml` 指向 Base `20261203.022926`。两个仓库不能混作同一快照。官方 source repodata 的 SHA-256 已校验；选中 SRPM 的下载哈希与 repodata 一致，元数据在 `inputs/metadata/`，原始 SRPM 在 `inputs/srpm/`，官方 ARMv7l buildlog 在 `inputs/buildlogs/`。

| 包 | 官方 SRPM / VCS | BuildRequires 项 | 原日志编译器 / LTO | 本轮决定 |
|---|---|---:|---|---|
| HarfBuzz | `8.2.2-0` / `bf1018b3a00c7ab4e7f719a25493a4f2b66138c2` | 6 | ARM Clang；未发现 `-flto` | 构建；C++ 字形处理与独立 `hb-shape` / `hb-subset` 入口 |
| RE2 | `20250812-1` / `59f54166d1ae3c6ab39d5da8bc9663b897741462` | 2 | ARM Clang；未发现 `-flto` | 暂缓；现有根缺 `abseil-cpp-devel` 和运行库，不能保持依赖身份做成对构建 |
| FFmpeg | `8.0.1-1` / `5fe76358596f66e955f005094e6f34ca525ab23d` | 0 | ARM Clang；未发现 `-flto` | 构建；多 DSO + 完整 `ffmpeg` 可执行程序、原生 `-benchmark` |
| gRPC | `1.76.0-0` / `d9ec9f6b65fdebbc0177a97fa1d8ac3e9ea67f88` | 17 | ARM Clang；未发现 `-flto` | 暂缓；Abseil、RE2、protobuf 静态包等依赖面大 |
| Cairo | `1.14.2-0` / `649c08f97d4bd03dd2e1e40d8a374f8dbe4598f7` | 14 | ARM Clang；未发现 `-flto` | 暂缓；本轮优先复杂 C++ 与完整应用入口 |
| FreeType | `2.13.2-1` / `9ee2fe223551e036621b22e6b5cd964ff2750f15` | 1 | ARM Clang；未发现 `-flto` | 暂缓；本轮优先上述两包 |
| EFL | `1.25.1-0` / `515314b5cf255032969b8a0be447084550fd4302` | 63 | ARM Clang；未发现 `-flto` | 暂缓；构建与功能覆盖成本过高 |

表中 VCS 来自官方 source repodata；完整 BuildRequires 与日志计数见 `analysis/candidate-screen.json`。官方 buildlog 中出现 ARM Clang 驱动，但没有逐条实际 `ld.lld` 进程证据，故**官方发布包的实际 linker 身份仍为 UNKNOWN**。本轮本地 A/B 的实际 linker 由 `execve.log` 确认。HarfBuzz 源包含 `perf/benchmark-shape.cc`，FFmpeg 提供原生 CLI benchmark；RE2 源包含测试与 benchmark 素材，但本轮不补齐 Abseil 以避免扩大范围。没有为筛选表中的未构建包估算收益。

## 构建边界与单变量

复用此前验证的只读 GBS 构建根 `experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0`，用 Bubblewrap 隔离两个独立 RPM 工作目录，`make -j1`，不修改全局宏、LLVM 源码或原始 SRPM。实际 Clang 22.1.8 SHA-256 为 `796d9c4650490199a50af32f3f1d56aa5e37f5516b6c6f959d4995dcd016325f`；实际 LLD 22.1.8 SHA-256 为 `9ecd1893b14dd19d8ffb8b582e48c1a4f1019b45019e1851e227c55b9ba57405`。路径与 `--version` 输出见 `analysis/toolchain.json`。

两侧共同保留官方 spec 的源码、发行版补丁、`-Os`、NEON/Thumb-2/softfp、GC 等已有参数；共同设置 `--thinlto-jobs=1`，仅 Candidate 加 `-flto=thin` 到编译及链接。没有加入 RELR、ICF、Orderfile、MLGO。对应 spec diff、完整 rpmbuild argv、编译与链接 `execve.log` 以及构建日志分别在 `runs/{harfbuzz,ffmpeg}/{baseline,thinlto}/`。

本机当前没有 ARM binfmt；为让 x86 构建控制端使用 ARM 交叉编译根，**两侧共同**指定 Autoconf `--build=x86_64`，绑定 x86 构建辅助工具。HarfBuzz 使用 QEMU 执行构建期 ARM `pkg-config`，并从两侧的 `%install` 移除官方未交付的 `hb-view`；当前根提供 Cairo-FT，导致它额外生成。FFmpeg 共同设定 cross/ARM 架构，并仅让构建期 `bin2c` 通过 QEMU 执行，使用隔离的 `install` 包装器补足现有 root 的 toybox applet 缺失。中间失败日志保存在 `runs/*_preflight_failure*`，没有改变最终 A/B 的单变量关系。这些共同环境适配意味着本地 RPM 不应宣称与官方 RPM 字节相同。

**官方环境漂移：**现有 `gbs_lld.conf` 指向 Base `20261119.042539`、Unified `20261120.082536`，本地根 Clang RPM 为 `22.1.8-1.6`；官方 2026-12-03 buildlog 使用 `22.1.8-3.1`。在日志列出的完整 build-root NEVR 中，HarfBuzz 仅 35/151 与现有根精确匹配，FFmpeg 14/115；明细在 `analysis/dependency-drift.json`。因此这是一份**同一本地根内可归因的包级 A/B**，不是对官方最新 Toolchain snapshot 的严格复现。进入 QB 前需由配置负责人提供匹配的 Base/Unified 依赖根，按同样的成对流程重做身份门禁。

## ThinLTO backend 与构建资源

| 包 | Baseline 对象 | Candidate 对象 | 编译参数证据 | 实际 LLD 链接进程 | 耗时 Baseline → Candidate | 进程树 RSS 采样峰值 |
|---|---|---|---|---:|---:|---:|
| HarfBuzz | 149 ELF | 149 LLVM bitcode | 188 条 Candidate 编译 execve 含 `-flto=thin`；Baseline 0 | 116 → 115 | 139.36 → 170.40 s | 740.6 → 626.9 MB |
| FFmpeg | 687 ELF | 625 LLVM bitcode + 62 native ELF | 860 条 Candidate 编译 execve 含 `-flto=thin`；Baseline 0 | 106 → 106 | 127.66 → 147.54 s | 255.0 → 369.1 MB |

所有统计取自 `analysis/backend-evidence.json` 与 `runs/*/*/result.json`。Candidate bitcode 输入由 `BC c0 de` 魔数确认；最终 RPM 中为 ARM ELF，实际 `ld.lld` 进程由 `strace execve` 确认，因此 backend **确实运行**。FFmpeg 的 native 对象展示混合对象链接可用。两侧观察到的目标编译命令均保持 `-Os`，未出现 `-O2` 覆盖。进程树 RSS 每 0.1 秒采样且重复计入共享页；两包构建曾交错，耗时和峰值仅为本次资源记录，不作为稳健构建效率回归判断。

函数符号分析见 `analysis/function-size-changes.json`：HarfBuzz 主库具名函数 3037→1991、subset 2950→1489，FFmpeg `libavformat` 1041→850；同时部分函数扩张，例如 `hb_subset_plan_execute_or_fail` 10500→76436 字节、`mov_read_stsd` 404→4164 字节。这与跨模块内联、内部化或死代码去除相容，但**不是导入次数或调用路径收益的直接证明**；没有 ThinLTO imports 文件，具体导入决策为 UNKNOWN。后续设备 workload 必须覆盖字形 shaping/subset 与 AAC 编码完整链路。

## ELF、RPM 与映射体积

下表的 RPM 仅合计交付主程序/共享库包，排除 devel、doc 与 debugsource；ELF 按不同实际文件各计一次，忽略 `.so` 软链重复。PT_LOAD 是文件大小总和，不是 PSS。

| 指标 | HarfBuzz Baseline | HarfBuzz ThinLTO | 差值 | FFmpeg Baseline | FFmpeg ThinLTO | 差值 |
|---|---:|---:|---:|---:|---:|---:|
| ELF 数 / ELF 总字节 | 8 / 38,014,072 | 8 / 33,705,488 | −4,308,584 (−11.33%) | 7 / 32,841,480 | 7 / 34,504,584 | +1,663,104 (+5.06%) |
| `.text` 总字节 | 948,284 | 850,608 | −97,676 (−10.30%) | 5,090,308 | 5,111,940 | +21,632 (+0.42%) |
| PT_LOAD 文件总字节 | 1,244,664 | 1,144,020 | −100,644 (−8.09%) | 6,380,060 | 6,359,296 | −20,764 (−0.33%) |
| 主 RPM 总字节 | 7,020,176 | 6,474,356 | −545,820 (−7.78%) | 8,405,540 | 8,877,088 | +471,548 (+5.61%) |

重点文件：`libharfbuzz.so` 的 `.text` 421,264→398,304、PT_LOAD 587,652→562,864；`libharfbuzz-subset.so` 的 `.text` 481,904→409,304、PT_LOAD 539,940→466,432。FFmpeg `libavcodec.so` `.text` 3,323,644→3,294,396，但 `libavformat.so` 532,252→561,584、`libavutil.so` 399,884→428,656，完整 `ffmpeg` executable 173,972→183,608。FFmpeg 的最终 ELF/RPM 增大主要不能由少量 `.text` 差值解释，非加载节和 RPM 压缩也有贡献。完整逐 ELF 表在 `analysis/elf-comparison.csv`，原始节/动态信息在 `analysis/elf-raw.json`。**任何文件或 PT_LOAD 变化都不是实测 PSS。**

## ABI、EHABI、安全与功能

15 个 ELF 的 SONAME、导出符号名/类型/可见性、架构、GNU_RELRO、GNU_STACK 可执行属性、W+X 与 TEXTREL 均无非预期变化。`readelf --unwind` 对两侧共 30 个 ELF 返回 0、无解析错误；这是格式检查，**没有完成 C++ throw 路径的运行时 EHABI 验证**。两包均没有交付公开 `.a` 或 `.o`。

HarfBuzz `libharfbuzz-subset.so` 新增 `DT_NEEDED=libgcc_s.so.1` 和 `GCC_3.5` 需求，新增未定义 `__aeabi_uidivmod`、`__aeabi_f2lz`；目标 loader/libgcc_s 兼容性必须在设备上确认。FFmpeg `libavcodec.so` 删除对 `__poll_chk@GLIBC_2.16` 的需求，属于依赖需求减少。完整逐 ELF 版本与安全记录在 `analysis/abi-version-security.json`。

本地 QEMU 只做功能冒烟，**不使用它的时延、CPU 或 RSS 作为 ARM 收益**：两侧 `hb-shape` 对固定字体/文本输出一致，`hb-subset` 输出 11,264 字节且 SHA-256 相同；两侧固定 12 秒 WAV→AAC→MP4 再解码成功，`mdat` AAC 数据 SHA-256 和解码 WAV SHA-256 一致。MP4 顶层 `moov` 因创建时间戳而有 12 字节差异，详见 `analysis/ffmpeg-smoke-compare.json`。`LD_DEBUG=libs` 证实冒烟加载私有 HarfBuzz/FFmpeg DSO。未测试真实设备、完整消费者功能、安全业务、异常展开或长期稳定性。

## 真机测试交付与下一步

`bench/armv7l-thinlto-public-pair.tar.gz`（SHA-256 `47edf2a83f5bf8fc1ce1a09f5e432fed77ee6c08cd4dbc376e88b7b8739dda52`）包含两侧私有 DSO/工具、固定 94,364 字节字体、固定 12 秒 WAV、ARMv7l benchmark 与有界 ABBA/BAAB 运行脚本。`bench/stage-sha256.json` 绑定载荷身份。`bench/RUNBOOK.md` 给出设备运行、映射核验、CPU/内存分开采集和停止条件。本轮**未连接任何设备**。

研发决策：

1. **HarfBuzz：Conditional GO 到设备性能 pilot。** 体积及加载段有明确下降，功能冒烟一致；设备先核验新增 `libgcc_s`/`GCC_3.5` 需求及业务字形/子集结果，再看真实延迟与内存。未获性能收益前不称其为性能优化成功。
2. **FFmpeg：Conditional GO 到有界设备性能 pilot，镜像推广当前 NO-GO。** DSO 内部和完整可执行程序的 ThinLTO 已生效，但主 RPM +5.61%、ELF +5.06%；只有真实编码/解码性能与完整业务兼容性证据能支持继续。
3. **RE2：本轮构建 BLOCKED。** 需要匹配快照的 Abseil 依赖根和可重复 benchmark 后再考虑，不能为凑数替换依赖。
4. **QuickBuild：BLOCKED。** 当前可复用根与目标 Toolchain 快照不一致；需先取得匹配 Base/Unified 根及正式设备性能结果，继续按包启用，不能全局打开 ThinLTO。

没有本轮真实 ARM 性能或 PSS 数字，也没有镜像级优化收益结论。

| Gate | HarfBuzz | FFmpeg |
|---|---|---|
| RPM_BUILD | PASS | PASS |
| THINLTO_BACKEND | PASS | PASS |
| STATIC_ABI | INCONCLUSIVE：新增 `libgcc_s` / `GCC_3.5` | PASS：导出及非预期依赖不变 |
| STATIC_EHABI_FORMAT | PASS：`readelf --unwind` 无错误 | PASS：`readelf --unwind` 无错误 |
| QEMU_FUNCTION_SMOKE | PASS：仅限定功能 | PASS：仅限定功能 |
| REAL_ARM_PERFORMANCE | NOT_TESTED | NOT_TESTED |
| REAL_ARM_MEMORY | NOT_TESTED | NOT_TESTED |
| IMAGE_QB_READINESS | BLOCKED：环境身份及设备门禁 | BLOCKED：环境身份、设备门禁和体积回退 |
