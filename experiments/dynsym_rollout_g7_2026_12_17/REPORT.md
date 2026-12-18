# G-7 镜像插件 DSO 筛选

**筛选完成，严格准入 BLOCKED。** 现有证据能确认 405 个 DSO 的 LLD 22.1.8 版本标记，发行工具链身份仍未确认。满足全部条件的可确认数量为 **0 DSO / 0 源码包**。工作范围为 Baseline 1247737 headed ARMv7l 的 G-2 清单。

| 证据口径 | DSO | 源码包 | .dynsym 代理 B | .dynstr 代理 B | .gnu.hash 代理 B | 合计代理 B |
|---|---:|---:|---:|---:|---:|---:|
| 全部门槛有证据 | 0 | 0 | 0 | 0 | 0 | 0 |
| 零镜像直接使用者、无 SDK 文件名命中、LLD 22.1.8 来源待核 | 405 | 89 | 374,352 | 1,905,919 | 93,588 | 2,373,859 |
| 上一行中按源码包 ≥ 50,000 B | 50 | 6 | 232,112 | 1,451,931 | 58,028 | 1,742,071 |

## 证据和口径

- 将 G-2 的 2,837 个 ELF 对齐到保存的详情表，三个输入中的 ELF SHA 全部一致。2,059 个 DSO 进入筛选，待核 405 个 ELF 的磁盘内容再次按 SHA 校验。405 指文件路径，其中两个 CoreCLR 文件内容相同但 inode 不同，共 404 个内容哈希；这对文件所属源码包未进入 50,000 B 榜单。 `DT_NEEDED` 使用者合并已有边、SONAME、文件名和已验证的镜像相对符号链接别名，同名多提供者从严计入。
- Base `20261214.053108` 与 Unified `20261214.135307` 的 `primary`、`filelists` 都与各自 `repomd.xml` SHA 匹配。以 RPM SHA 关联 122 个 Base 和 699 个 Unified 的 ARMv7l/noarch `-devel` 包，821/821 均有文件清单，合计 2,048 条 `.so` 文件路径和 1,613 条 `.pc` 文件路径。
- SDK 筛查按文件名、SONAME 和验证后的别名匹配，统一 `lib` 前缀及连字符。同源码包有其他开发元数据时在表中列出。仓库文件列表只有路径，异名软链接实际目标、`.pc` 中的 `Libs:` 以及 CMake SDK 导出都需要下一轮核对。OpenUSD 和 singleo 尤其需要补这部分证据。
- 发行链接器采用按 ELF SHA 匹配的 G-2 与既有链接器核验表。已知 bundled/vendor 和预编译路径排除。 `LLD_22.1.8_PROVENANCE_UNVERIFIED` 是 ELF 或匹配 debuginfo 的版本标记。正式准入需精确产物的最终链接记录及工具链来源证据，或等价的可验证记录。
- 白名单取镜像任意 ELF 导入的名字，加 D-13：在至少两个镜像 DSO 定义的非函数同名符号，含 OBJECT、TLS、COMMON、NOTYPE 和 C++ guard、局部静态数据、RTTI、vtable 相关前缀。一条在包内外的同名定义都足以触发保留。 `.dynstr` 只计未被保留符号、动态标签或版本项继续引用的字符串字节。 `.gnu.hash` 按每个待隐藏条目 4 B 估算并以该节大小封顶。估算仍须扣除后续查到的动态入口和包内构建期使用者，实际链接节布局也可能变化。

## 建议排入后续只读预检

1. **nnstreamer 的 TFLite filter**。单 DSO 代理值 983,412 B，占源码包代理值约 97%。优先确认该 DSO 的构造器注册、GModule 查找和 Tizen 链接器来源。G-2 记录的公开构建依赖缺口也需复核。
2. **eventsystem 的 ESD group 模块**。单 DSO 194,021 B，有明确目录、源码加载器及固定 `ESD_GET_MODULE`。以该模块为首个叶子范围。
3. **dali3-extension 的 Chromium Web Engine 插件**。单 DSO 61,586 B，四个固定查找名在镜像已全部确认。优先核查 `dali3-extension.pc` 及包内使用者，再考虑同包其它插件。

## 可复核输入

| 文件 | 内容 |
|---|---|
| [candidates.csv](candidates.csv) | 源码包排名、当前各节大小和分项代理值、插件目录、加载器候选及同源 SDK 元数据 |
| [top5.md](top5.md) · [source-lookups.csv](source-lookups.csv) | 每个包一次源码文件核查、公开 URL 和 SHA |
| [elf-screen.csv](elf-screen.csv) · [elf-estimates.csv](elf-estimates.csv) | 每个 DSO 的条件状态和 SHA，以及待核组的逐文件估算 |
| [metadata-inputs.csv](metadata-inputs.csv) · [screen-summary.json](screen-summary.json) | 快照元数据来源、SHA 和计数 |
| [screen.py](screen.py) · [SHA256SUMS](SHA256SUMS) | 复算脚本和结果哈希 |

复算入口。变量分别指向 G-2 索引、Baseline 详情与解包根、G-3 已存 primary/repomd 目录、G-7 filelists 目录、Baseline 元数据目录和既有链接器核验 TSV。

```sh
python3 -B experiments/dynsym_rollout_g7_2026_12_17/screen.py \
  --index "$G2_INDEX" --details "$BASELINE_DETAILS" --rootfs "$BASELINE_ROOTFS" \
  --primary "$SNAPSHOT_PRIMARY" --filelists "$SNAPSHOT_FILELISTS" \
  --image-primary "$BASELINE_METADATA/baseline-base-primary.xml.gz" \
    "$BASELINE_METADATA/baseline-unified-primary.xml.gz" \
  --linkers "$TARGET_LINKER_EVIDENCE" --output "$G7_OUTPUT"
```

G-2 索引 SHA-256 为 `c330b23bfaf12ab23939af46a90bd2e758e7f2d7f62fa36c643af9b09d4f5945`。链接器核验 TSV SHA-256 为 `e27f177289da18159495265727decf9d8c87f8cebd91fb17b8bea3f08a2e517e`。构建、运行和实测节省量均为 NOT_TESTED。
