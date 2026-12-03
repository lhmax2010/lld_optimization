# G0 关联复核

G0 输入来自固定提交 `51b09bc6463bca0de6afbf22cb947329c2f6a1eb`。上一轮输入为 `2026-12-03-dso-image-potential/` 中已归档的全量边及逐入口模拟输出。原始 G0 三轮和局部哈希回执保留于本地 `LLD_Image_Check/results/2026-12-03-dso-g0/inputs/g0/`。归档中也保留 `all-contexts.json`，含 257 个去重旧场景的全部匹配状态。

从工作区 `LLD_Optimization` 复核。下面的程序只读取快照、历史 Inventory 和旧闭包输出。写入新临时输出目录。

```bash
workspace="$PWD"
repo="$workspace/lld_optimization_publish"
results="$(realpath ../LLD_Image_Check/results)"
archive="$results/2026-12-03-dso-g0"
out="$(mktemp -d)"
g0path=experiments/system_runtime_memory_hotspots/g0/run_20261203_root
git -C "$repo" show "51b09bc:$g0path/SHA256-MANIFEST.json" > "$out/g0-pinned-manifest.json"
python3 -B "$repo/experiments/dso_lightweight/image_potential/g0/join_g0.py" \
  --static "$results/2026-12-03-dso-image-potential" --workspace "$workspace" \
  --g0 "$archive/inputs/g0" --g0-manifest "$out/g0-pinned-manifest.json" --out "$out"
(cd "$archive" && sha256sum -c --quiet SHA256SUMS)
```

| 文件 | 内容 |
| --- | --- |
| [summary.json](summary.json) | G0 输入哈希、三轮有效进程数、关键文件身份验证和历史场景覆盖 |
| [idle-observed.tsv](idle-observed.tsv) | 旧入口和候选边在同一设备进程中的共映射，每行一个预计退出对象。其他共映射的匹配 ELF 所请求的 SONAME 单列 |
| [edge-exposure.tsv](edge-exposure.tsv) | 逐边去重进程数及同一候选内退出路径的观测页成本 |
| [focus-hotspots.tsv](focus-hotspots.tsv) | 重点库全体 G0 映射进程数与内存指标、设备路径哈希、旧图退出覆盖 |
| [focus-consumers.tsv](focus-consumers.tsv) | 重点库按设备 `exe` / `comm` 分组的三轮观测。按文件配对即可核查汇总 |

用于发现其他依赖请求时，仅检查当前进程内同时映射、路径与 SHA 匹配的 ELF。库名来自旧删边模型。该匹配表示另一个 ELF 请求同名 SONAME，实际解析范围和绑定需要 loader 证据。设备原始进程、VMA 快照和局部文件哈希输出保留在本地。
