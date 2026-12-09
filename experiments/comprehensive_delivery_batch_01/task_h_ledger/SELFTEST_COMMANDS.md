# Saved-input self-test

Run from `/home/linhao/lss/LLD_Optimization`. These commands read existing CSVs and write only into this task directory.

```sh
python3 experiments/comprehensive_delivery_batch_01/task_h_ledger/binary_diff_report.py \
  experiments/thinlto_gstreamer_product/analysis/elf-comparison.csv \
  experiments/comprehensive_delivery_batch_01/task_h_ledger/gstreamer-thinlto-binary-diff.md \
  --label 'GStreamer ThinLTO RPM pair'
python3 experiments/comprehensive_delivery_batch_01/task_h_ledger/binary_diff_report.py \
  experiments/quickbuild_image_validation/matched_baseline_1247737/relr-elf-pairs.csv \
  experiments/comprehensive_delivery_batch_01/task_h_ledger/relr-image-binary-diff.md \
  --label 'Guarded RELR matched-source image pair'
```

Expected observations from the saved inputs are 157 and 2,838 numeric paired rows, respectively, and sums −107,556 B and −6,783,840 B. This check validates parsing/accounting only; it does not validate build comparability or causal attribution.
