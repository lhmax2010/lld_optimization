# 输入、复跑及数据字典

永久结果目录为 `LLD_Image_Check/results/2026-12-03-dso-image-potential/`。本次重算直接使用 `2026-12-02-dso-dynsym-screen/` 的有序边、逐根闭包、版本、符号表及解析器。三套符号补充表从上一轮 scratch 复制到本次 `inputs/`。本轮没有重新从镜像或 RPM 提取 ELF。已公开输入身份见 [三镜像 manifest](../../quickbuild_image_validation/p0/build-manifest.json)。

在与 `LLD_Image_Check` 同级的原 `LLD_Optimization` 工作区运行，`repo` 为含本报告的 Git checkout。使用新的输出目录可避免覆盖原证据。

```bash
repo="$PWD/lld_optimization_publish"
archive="$(realpath ../LLD_Image_Check/results/2026-12-03-dso-image-potential)"
prior="$(dirname "$archive")"
out="$(mktemp -d)"
python3 -B "$repo/experiments/dso_lightweight/image_potential/edge_rollup.py" \
  --previous "$prior/2026-12-02-dso-dynsym-screen" --supplements "$archive/inputs" --out "$out"
python3 -B "$repo/experiments/dso_lightweight/image_potential/link_rollup.py" \
  --logs "$PWD/evidence/logs" --diagnose "$repo/analysis/dso_diagnose/dso-diagnose.py" \
  --archive "$prior/2026-12-02-session-d-archive" --out "$out"
(cd "$archive" && sha256sum -c --quiet SHA256SUMS)
(cd "$archive" && sha256sum -c --quiet SOURCE_INPUTS.sha256)
```

| 输出 | 含义 |
| --- | --- |
| [edge-summary.json](edge-summary.json) | 每个镜像及 namespace 的覆盖、互斥分类、效果与可重叠风险。所有 ELF 以路径记录，保留路径别名解析。 |
| [baseline-executable-candidates.tsv](baseline-executable-candidates.tsv) | Baseline 模型可缩小可执行根闭包的 100 条边，包含风险、owner hash、可能退出路径及入口数。 |
| [libpsl-closure.tsv](libpsl-closure.tsv) | 现有边的五个可执行根，列出退出成员、符号变化数及退出成员 `PT_LOAD p_filesz` 合计。 |
| [link-summary.json](link-summary.json) | 历史可见命令与作用域统计，另列三个由现存最终 linker trace 得到的实效判定。原日志文件在归档的 `historical-logs.csv` 有逐文件 SHA-256。 |
| [inheritance-examples.tsv](inheritance-examples.tsv) | 三个例子的历史赋值、精确 trace 或其他镜像对齐线索，包含源哈希及证据级别。 |
| 本地 `edges.csv.gz` | 所有镜像的全量边账本。键为 `image, namespace, owner, edge_index`。包含被直接约束拒绝的边、接续模拟的类别及风险。 |
| 本地 `contexts.csv.gz` | 每个已模拟边的独立 owner 根及发生可达、顺序或未解边变化的启动根，含实际模拟退出、加入的路径，提供者变化计数和模型内文件字节。相同对象的尺寸可在多条边或多个入口重复出现。 |

闭包依赖解析使用原静态加载模型。候选模拟保留真实 `DT_NEEDED` 的位置，其余输入、镜像 cache、搜索目录及解析标识固定。依赖图中出现两个同 SONAME 的 DSO 时按上下文重算。符号风险根据保留对象的现有动态导入和第一可匹配的动态提供者，计入版本名及 ARM COPY 特例。动态查找和插件只作为线索。缺少程序运行环境、目标应用的后加载集合及会改写解析范围的配置时，结论只适用于已覆盖的静态模型。 [dso-diagnose 边界](../../../analysis/dso_diagnose/README.md)

日志统计只接受逐行可辨认的字面命令，展开已打印的 `-Wl` / `-Xlinker` 参数交给原诊断器。有 2 条命令缺响应文件内容，另 1,506 个可能相关文本行无法完成 shell 分词。行计数可能重复同一个构建目标，分母为成功建模的命令记录。既有精确 trace 保留了独立的最终 argv 证据。

[RESULTS.sha256](RESULTS.sha256) 固定全量台账及主要汇总的 SHA-256，可在本地归档校验。
