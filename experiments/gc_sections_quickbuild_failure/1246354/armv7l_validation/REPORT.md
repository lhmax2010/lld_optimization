# Guarded GC：ARMv7l 已发布产物阶段性验证

**结论：ARMv7l 包构建成功，headed ARMv7l 镜像未发布。镜像级 GC 覆盖率和轻量化收益为 BLOCKED；完成了五组 RPM 的有限静态配对，不能将跨 Base 差值归因于 Guarded GC。** 本轮没有提交新 QuickBuild、生成镜像、修改 LLVM Patch、恢复 AArch64 构建环境或接触设备。

## 1. 产物可用性

| 检查项 | 实测结果 |
|---|---|
| [父任务 1246354](https://quickbuild.tizen.org/build/1246354/overview) | Failed，原因是 AArch64 子任务失败 |
| [ARMv7l 子任务 1246358](https://quickbuild.tizen.org/build/1246358/overview) | Successful；[GBS 报告](https://quickbuild.tizen.org/download/1246354/html/GBS%20Reports@%5E@standard-armv7l/index.html)列出 1,006/1,006 包成功，0 构建/依赖展开错误 |
| Candidate RBS 快照 | `tizen-unified-toolchain_20261202.093300`，`build.xml`、源码 manifest、RPM 仓库和镜像配置可读取 |
| ARMv7l RPM 仓库 | `repodata/repomd.xml` 与 primary 元数据存在；primary 压缩文件 SHA-256 `61f0263f189662473f88501982cc20d0339bf3ebbd19912af290212552e54953` 与 repomd 一致。元数据含 3,114 个 ARMv7l RPM 记录、129 个 noarch 记录 |
| headed ARMv7l 镜像 | QuickBuild 显示 `Not Finished`、无下载 URL；RBS 根目录无 `images/`，仅有 `builddata/images/standard/images.xml` 和 KS 配置；snapshots 目录的此版本返回 404 |
| 镜像 checksum / manifest | 未发布，无法校验或扫描 rootfs |

`publication-status.json`、`raw/gbs-armv7l-report.html`、`raw/build.xml`、`raw/repomd.xml` 和 `raw/download-manifest.json` 保留原始证据及哈希。这里的仓库记录数是 RPM 元数据条目数，不是已安装镜像包数。

## 2. Toolchain 与对照身份

Candidate Base 为 `tizen-base-toolchain_20261202.015542`。其源码 manifest 和实际发布的 **ARMv7l** `llvm-22.1.8-3.1` RPM 均标记 VCS `83fc3e2a800afcbf298ecf13e870a3a74dc546e9`，与本地保存的 Guarded GC 提交一致；ARMv7l RPM SHA-256 为 `86d10951150e4a7bf024d0a5056cf9f042baf51f20029752935a56622d57cf97`，其中 `/usr/bin/lld` SHA-256 为 `7c40eb9f81b66126e5e396ecc4bee9f2fbc836b345d827617fa9921076f50869`。这证明 **目标架构打包了该提交**；下游每次链接实际执行的 linker 二进制哈希仍为 UNKNOWN。见 `raw/arm-llvm-identity.json`。

作为观察参考，1246357 Unified 与本 Candidate 的 **1,028 个源码项目提交完全相同**；ARMv7l+noarch 仓库各有 3,243 个同名/架构 RPM 记录，NEVR 差异为 0，但 2,758 个 RPM 归档 SHA 不同。两者 Base 快照分别为 `20261127.122133` 与 `20261202.015542`，LLVM VCS 分别为 `de305f2c...` 与 `83fc3e2a...`。因此 **不是严格单变量 A/B**，即使源码/NEVR 相同，也不能将全部二进制变化归因于 GC。见 `input-comparison.json`。

## 3. 有界组件级静态观察

复用 Phase 4A 的 `parse_elf`/`enrich`，仅下载五组同源、同 NEVR 的 ARMv7l RPM；每个 RPM 用 primary 元数据校验 SHA-256 和大小。通过 `rpm2cpio` 流式读取正规 ELF 文件，不安装 RPM，也不运行 ARM 程序。`scan_components.py`、`rpm-downloads.json`、`component-elf-pairs.csv` 和 `component-elf-details.json` 可复核全部 39 个配对 ELF。

| 包 | RPM 字节差值 | 配对 ELF | 完全同哈希 | ELF 字节合计差值 | `.text` 差值 | 解释边界 |
|---|---:|---:|---:|---:|---:|---|
| enlightenment | +220 | 4 | 4 | 0 | 0 | 已有显式 GC，产物 ELF 相同 |
| libgrpc | +3,620 | 23 | 23 | 0 | 0 | 日志有显式 GC 环境标志，最终 argv 未留存 |
| libphonenumber | −504 | 2 | 0 | −176 | −16 | spec 覆盖 LDFLAGS 后可能进入新默认路径；不能单凭差值证明 |
| lightweight-web-engine-profile_common | +1,488 | 8 | 0 | 0 | 0 | 8 个 ELF 大小相同；其中 6 个 PT_LOAD 内容哈希相同，2 个不同 |
| nsjail | −60 | 2 | 2 | 0 | 0 | 最终 clang++ 命令明确含 `--gc-sections`，新默认分支被排除 |
| **限定样本合计** | **+4,764** | **39** | **29** | **−176** | **−16** | 不是镜像收益，也不是可归因 GC 收益 |

两份变化的 ELF 是 `libgeocoding.so.7.0`（−80 B，`.text` 不变）和 `libphonenumber.so.7.0`（−96 B，`.text` −16 B）。两者 SONAME、DT_NEEDED、导出符号签名与所查硬化属性相同，`.init_array` 大小相同；**两者均移除了对 `libstdc++.so.6:GLIBCXX_3.4.32` 的版本需求**，对应未定义动态符号 `_ZSt21ios_base_library_initv` 也不再出现。该版本需求变化由已发布 ELF 直接证实，但其因果机制仍未通过同输入链接 map/最终 argv 确认，不能当作 GC 的已证收益或完整运行时兼容性结论。`abi-differences.json` 单独记录这一项。

`libphonenumber` 构建日志先有系统 `--gc-sections`，随后 spec 将 `LDFLAGS` 覆盖成 `-Wl,--as-needed`；日志只显示 CMake 的链接摘要，没有完整最终链接 argv。它是**可能**受 Guarded GC 默认路径影响的样本，不是已证实触发的样本。`nsjail` 最终 clang++ 命令明确携带 `--gc-sections`；enlightenment、LWE 与 gRPC 的构建环境日志也含显式 GC 标志，但后三者目标级最终 argv 不全。已保存补丁在 `lld/ELF/Driver.cpp` 仅对符合 guard 的 ELF32 little-endian ARM 普通最终链接、且没有显式 GC 开关时设置默认 GC。因此仓库级 guard 合格 ELF 数、实际重新链接 ELF 数和被移除的 section 数量均为 **UNKNOWN**。见 `link-evidence.json` 与 [已保存源码 diff](gc-guard.diff)。

## 4. 是否可独立生成镜像

**有可用构建材料，但目前不能证明可生成与原 QuickBuild 等价的 headed 镜像。** Candidate RPM 仓库和 headed ARMv7l KS 均存在；KS 的 repo URL仍含 `@BUILD_ID@` 占位符，并引用 `latest` Base 仓库，必须冻结为 Candidate 的准确 Unified/Base URL。当前宿主没有 `mic` 命令，也没有此失败任务的已解析镜像包 manifest、完整镜像生成命令、生成日志或官方 SHA256SUMS。单靠 KS 文件与 3,243 个候选仓库记录无法证明依赖闭包、boot/ramdisk 生成及最终压缩参数一致。故本轮没有自行组装镜像；任何独立生成品都需单独标识来源和完整 checksum，不能冒充 QuickBuild 1246354 的已发布镜像。

## 5. 阶段性决策

1. **目标架构包链通过**：ARMv7l 1,006/1,006 包成功，Guarded GC 提交存在于发布的 ARMv7l LLVM RPM。对五包样本没有发现硬化标志倒退；功能和运行时未测试。
2. **镜像级验证结束于 BLOCKED**：无 headed 镜像、无镜像 checksum/rootfs，不能运行 Session C 全镜像 Inventory，也不能给出镜像体积、System PSS 或真实设备结论。五包跨 Base 数据仅供后续定位。
3. **AArch64 enlightenment 问题交由 CI/组件 owner**：既有[收敛报告](../convergence/REPORT.md)将失败定位于 `%check` 的 trace 字符串断言；失败当次 trace、两个 no-op span 实际耗时和最终 linker argv 仍缺失。包级重试已判定 [BLOCKED](../package_retry/REPORT.md)。本轮不再恢复其环境、不重复分析 trace。
4. 若以后获得同输入 Parent Baseline 或由 CI 发布可核验的 GC headed 镜像，再运行全镜像 GC 覆盖、ELF/RPM/Rootfs/Image 配对；在此之前不推广镜像收益声明，不重启 QuickBuild。

| 门槛 | 状态 |
|---|---|
| ARMv7l package build | PASS |
| ARMv7l Guarded GC LLVM RPM identity | PASS；实际每次链接器身份 UNKNOWN |
| ARMv7l headed image publication/checksum | BLOCKED |
| GC default-path coverage | INCONCLUSIVE |
| 五包 ELF/RPM 静态观察 | PASS（数据采集）；因果归因 INCONCLUSIVE |
| 全镜像大小、ABI、运行时/内存 | NOT_TESTED |
| AArch64 enlightenment `%check` | BLOCKED，待 CI/owner |

## 复核命令

```bash
sha256sum -c SHA256SUMS
python3 scan_components.py
python3 -m json.tool publication-status.json >/dev/null
python3 -m json.tool input-comparison.json >/dev/null
```

所有新增文件均在本目录；`SHA256SUMS` 校验本地文件，`rpm-downloads.json` 和 `raw/download-manifest.json` 分别保存 RPM 与仓库元数据的官方 URL/哈希。GitHub 发布副本不包含大型 RPM、提取的 ELF 或含默认账号设置的 KS 原文；可按已保存 URL/哈希复取。旧报告、LLVM Patch、GBS 配置和设备未修改。
