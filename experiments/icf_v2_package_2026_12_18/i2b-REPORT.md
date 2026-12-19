# I‑2b · 固定 ARM 填充布局测试的链接模式

**PASS。** 在 I‑2 留存的两个可重定位测试目标文件上用 `llvm-readelf -sW` 检查符号表，并用 `llvm-readelf -SW` 映射输入节索引。`arm-bl-v6.s` 的 `.text.4`、`.text.5` 与 `arm-thunk-multipass-plt.s` 的 `.text.03`–`.text.07` 均无符号条目，包括映射符号和节符号。七个节均通过门槛。[对象 SHA-256、节索引与符号证据](i2b-symbol-audit.json)

03a 只在 `arm-bl-v6.s` 第 3、10、16 行及 `arm-thunk-multipass-plt.s` 第 3、9 行的 `ld.lld` RUN 行末尾追加 `--icf=none`。这些链接的 FileCheck 断言都要求保留填充节布局。完整 `lld/test` 树对比确认只有这五行不同。链接器 SHA-256 与 I‑2 相同。[03a](../../patches/03a-tizen-default-icf-pin-layout-tests.patch) · [应用顺序](../../patches/README.md)

同一构建树、同一 lit 并行度下完整运行 `check-lld`，发现 3,184 项，2,559 项通过、0 项失败、625 项不支持。发现数及不支持数与 I‑2 一致。[回归摘要与日志 SHA-256](i2b-check-summary.json)
