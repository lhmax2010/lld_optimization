# Phase 3.3b 离线复验

使用 Python 3.11+，从 Orderfile/research/phase3/ 执行。公开模拟器读取归档数据。

```bash
set -euo pipefail
study=evidence/3.3b
results=$(mktemp -d)
python3 -B -m unittest discover -s startup_layout -v
PYTHONHASHSEED=0 python3 -B startup_layout/simulate.py --inputs "$study" --output "$results/first"
PYTHONHASHSEED=173 python3 -B startup_layout/simulate.py --inputs "$study" --output "$results/second"
for artifact in model-validation.json simulation.json modeled-orders.tsv; do
  cmp "$study/$artifact" "$results/first/$artifact"
  cmp "$results/first/$artifact" "$results/second/$artifact"
done
cmp HYBRID_LAYOUT_COMPARISON.tsv "$results/first/HYBRID_LAYOUT_COMPARISON.tsv"
cmp "$results/first/HYBRID_LAYOUT_COMPARISON.tsv" "$results/second/HYBRID_LAYOUT_COMPARISON.tsv"
```

公开顺序表使用匿名节 ID。下方可选复核使用原归档的只读 Map/ELF、G0 输入锁、ET_REL 和 archive member 提取件。将 retained_evidence 设为具备这些原件的 Phase 3 evidence 目录。

```bash
python3 -B startup_layout/freeze_inputs.py --retained-root "$retained_evidence" --output "$results/extracted"
for artifact in sections.tsv explicit.tsv edges.tsv artifact-metadata.json; do
  cmp "$study/$artifact" "$results/extracted/$artifact"
done
python3 -B startup_layout/audit_rank_names.py --retained-root "$retained_evidence" \
  --orders "$results/first/modeled-orders.tsv" --output "$results/ranks.json"
cmp "$study/rank-identity-audit.json" "$results/ranks.json"
```

[已执行复验](test-results.json) · [冻结输入](input-hashes.json) · [模型报告](../../OFFLINE_LAYOUT_MODEL_VALIDATION.md)
