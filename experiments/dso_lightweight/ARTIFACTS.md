# Session D 产物和哈希

永久归档目录为 `LLD_Image_Check/results/2026-12-02-session-d-archive/`。仓库提交保存报告、诊断工具、最小测试、选取的原始文本证据和哈希索引。ELF、RPM、调试信息、完整符号与 loader 证据、sysroot、对象文件和工具链保留于本地归档或原证据目录。

| 产物 | 本地路径，相对于归档目录 |
| --- | --- |
| libpsl A/B | `libpsl/{A,B}/libpsl.so.5.3.2` 和 `libpsl/{A,B}/libpsl-0.21.0-1.1.armv7l.rpm`。同 NEVR 的 A/B 以哈希区分。各自的未剥离 ELF、debug、实际链接 argv、map 及验证原始回执在同目录。 |
| libpsl 精确重链输入 | `libpsl/link-inputs/` 的两个 A/B 共用对象、`libpsl/config.h`、原构建脚本、`inputs/libpsl/link-root/` 的已使用链接器、启动对象、链接脚本及库、`inputs/libpsl/` 的 SRPM、发布 RPM 和冻结 curl root。原配置和历史 chroot 位置见 `libpsl/build-root.txt` 及 `prior/package-ab-input-hashes.json`。快照范围为保留的重链及诊断文件，完整构建 chroot 仍在原位置。 |
| Bluetooth A/B | `bluetooth/{A,B}/libtizen_bluetooth.so` 和相应未剥离 ELF、GYP、编译与链接命令、验证记录。发布 RPM、发布版两个 DSO 和 SRPM 保留于 `inputs/bluetooth/`。实验产物处于模块 ELF 粒度。 |
| Bluetooth 构建输入 | `inputs/bluetooth/` 的源包、源码、依赖 RPM、A/B Ninja 命令、编译包装器及 sysroot、runtime root 的归档。`candidate-objects.tar.gz` 含 20 个 B 对象及生成的 `bluetooth_api.cc`。原工作树在 B 编译时复用了 A 的对象路径，A 的独立对象文件没有留存。A 的最终产物、源、依赖和命令仍可核查。 |
| LLVM/运行时输入 | `inputs/toolchain/` 中有 Bluetooth 实际使用的 Clang/LLD、配套工具链 RPM 和相同的 QEMU 解释器。Bluetooth 的 159 条依赖 RPM 回执均与本地文件逐条核对。libpsl 的 A/B 使用 `inputs/libpsl/link-root/` 中冻结的 Clang 22.1.8、GNU ld 2.43 与链接输入。 |
| TFLite 停止证据 | 同级的 `2026-12-02-dso-package-ab/tflite/` 原目录保存 A/B、原始 symbol/provider 清单以及模型校验日志。仓库提供 [停止回执](evidence/tflite/disposition.json) 和 [原目录哈希](PRIOR_EVIDENCE.sha256)。 |

[LOCAL_ARTIFACTS.sha256](LOCAL_ARTIFACTS.sha256) 包含保留文件完整 SHA-256，包括每个 A/B ELF、RPM、调试产物、明确保留的编译或链接输入以及验证原始记录。[INPUT_SYMLINKS.tsv](INPUT_SYMLINKS.tsv) 从 `inputs/` 定位输入的 symlink 清单。tar 文件的整体哈希覆盖内部路径和链接元数据。原三轮 SHA-256 清单保存于 `prior/`，原目录仍可独立校验。

在本地 `LLD_Image_Check/results/` 运行以下命令验证归档和前序证据。

```bash
archive=2026-12-02-session-d-archive
(cd "$archive" && sha256sum -c --quiet LOCAL_ARTIFACTS.sha256)
sha256sum -c --quiet "$archive/PRIOR_EVIDENCE.sha256"
for run in 2026-12-02-dso-{dynsym-screen,package-ab,visibility-followup}; do
  (cd "$run" && sha256sum -c --quiet SHA256SUMS) || break
done
```

已选入版本库的 ELF 布局摘要、诊断回放和状态 JSON 直接由保留证据提取。另保留原 A/B 指标、loader 清单、符号绑定及功能探针文本。TFLite 停止回执中的归档路径使用相对于结果根的路径，Bluetooth eager 文本从原 gzip 解包。CSV 的换行已统一为 LF，弱绑定表用 `unresolved` 标出空的候选提供者。
