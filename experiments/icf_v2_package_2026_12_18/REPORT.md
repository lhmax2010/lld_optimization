# Dali3 adaptor · Safe ICF ARM EHABI v2

## 1. 冻结输入

实验使用 Unified `20261214.135307` 和其 `build.xml` 指定的 Base `20261214.053108`，项目配置 SHA-256 为 `4f9f17e1e3aa7d97b4018c7925491502882c3c1b767735e7b8bb3df1b9d4d489`。源包为 `dali3-adaptor-3.0.0-1.src.rpm`，源码提交为 `d83b5df23341f62d9860d1fd5eff81c8a8f592d9`。459 个构建依赖的 NVR 与官方成功日志逐项匹配，其中 430 个按 SHA-256 复用，补充下载 29 个。10 个非调试发布 RPM 全部通过快照元数据 SHA-256 校验。GBS 使用这对本地冻结仓库。[输入摘要](freeze-summary.json) · [依赖与 URL](frozen-inputs.csv) · [发布参考 RPM](published-rpms.csv) · [官方成功日志](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261214.135307/builddata/buildlogs/standard/armv7l/succeeded/dali-adaptor.buildlog.txt)

[T2](step0/REPORT.md) 已识别发布版加速 LLD 为 `95c7d1dad5a48978671416e329a63ba3140a40818f8cfa30394319c0667d2792`。默认 ICF 关闭。本次包级 Baseline 仍须使用实际 execve 确认这枚二进制。

## 2. 构建口径

Baseline 使用原版 spec、ARMv7l、单个 GBS 包构建线程、原发布的 `make -j8`。宿主 LLD 从 `llvm-22.1.8-1.8.src.rpm` 展开的源码开始，按 spec 顺序应用四个打包补丁。L0、L1（追加 03）、L2（继续追加 04、05、05b）复用同一 CMake/Ninja 构建树。宿主构建采用 x86-64 静态链接、Release `-O2`、ThinLTO，禁用依赖宿主缺失静态库的可选库，连同其他宿主差异由 L0 对每个最终链接的字节复现门槛约束。[构建脚本](build_lld.sh) · [LLVM 输入 URL 与 SHA](step0/public-inputs.tsv)

隔离 GBS 与宿主 LLD 构建并行开始。CMake 配置预检先遇到仓库外已保存的 CMake 启动器无法导入 Python 模块，改用该副本的独立 CMake 二进制。随后修正规程中的 linker 选项，确保首次编译器探测也使用 LLD。实际 Ninja 编译只启动一次。在 Baseline 门槛失败后中断 L0，Ninja 最后一条进度为 `1869/2205`，退出码 130。L1、L2 及 L2 `check-lld` 均为 `NOT_TESTED`。[宿主构建摘要](host-lld-summary.json)

## 3. Baseline 发布复现门槛 · FAIL

原版 GBS 构建退出码为 0，生成的 10 个非调试 RPM 与参考 RPM 清单一致。运行时 ELF 有 9/10 与发布 RPM 逐字节一致。唯一差异位于 `usr/lib/libdali3-adaptor.so.3.0.0`。

| 证据 | 结果 |
|---|---|
| 差异节 | `.text`、`.rodata`、`.data`、`.data.rel.ro`、`.gnu_debuglink` |
| 差异程序头及对应文件范围 | `1:LOAD`、`2:LOAD`、`3:LOAD`、`4:LOAD`、`7:GNU_RELRO` |
| execve 中识别的实际链接 | 14 条均使用 `/emul//usr/bin/lld`，SHA-256 `95c7d1dad5a48978671416e329a63ba3140a40818f8cfa30394319c0667d2792` |
| L0 输入登记 | 7 条已登记可定位产物，7 条未能从留存目录规则定位产物。完整输入闭包尚未验证。 |

证据保留了每个运行时 ELF 的双侧 SHA-256、差异节和段，以及原始构建日志和 execve 记录的 SHA-256。按任务书在列出差异后结束，原因归因留为 `UNKNOWN`。[逐 ELF 核验](baseline-elf.csv) · [构建及链接器摘要](baseline-summary.json) · [已登记链接](baseline-link-inventory.csv)

## 4–5. Candidate 与验证 · NOT_TESTED

L0 逐字节等价重放、可选 L1 误合并审计、Candidate RPM 构建及 argv 审计、体积 A/B、合并审计、严格 ABI、强符号解析、QEMU 双次 `dlopen`、H1 异常探针及组件渲染均为 `NOT_TESTED`。本轮没有形成可归因的 Safe ICF v2 包级收益。
