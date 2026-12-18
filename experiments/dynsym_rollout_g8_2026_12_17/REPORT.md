# G-8 插件动态符号只读预检

范围为 G-7 中的 nnstreamer、eventsystem 和 dali3-extension，ELF 估算基于 Baseline 1247737。三包共用 Unified `20261214.135307` / Base `20261214.053108`，两端 repomd.xml 均在本轮重新取得并与保存的 SHA 一致。[快照输入](metadata-inputs.csv)

| 源码包 | 预检结论 | 叶子 | 叶子静态代理值 | ARMv7l 依赖解析 |
|---|---|---:|---:|---:|
| [nnstreamer](nnstreamer/REPORT.md) | BUILD，仅 TFLite filter | 17 | 954,594 B（首个目标 937,594 B） | 345，缺失 0 |
| [eventsystem](eventsystem/REPORT.md) | NOT_BUILD，ESD group 需保护，metadata 无节省 | 1 | 0 B | 231，缺失 0 |
| [dali3-extension](dali3-extension/REPORT.md) | NOT_BUILD，缺少适用于 Chromium 插件的无设备功能入口 | 1 | 61,415 B | 479，缺失 0 |

BUILD 表示可进入后续构建批次。首道门槛是未修改的 Baseline ELF 与同快照发布 RPM 逐字节一致，并从实际 execve 和二进制 SHA 核对 Tizen LLD。候选随后须证明只改指定最终链接、严格 ABI、强符号解析和 A/B 功能门槛。

估算沿用 D-2/D-11/D-13，同时保留已观察到的镜像和包内测试导入、固定查找入口、全部 C 链接名和同名多处定义的非函数符号。动态字符串表扣除保留符号、动态标签及版本记录仍引用的范围，GNU hash 以每条 4 B 为代理并以节长封顶。包内其他构建期 ELF 的最终 argv 和导入集需在 Baseline 重新核对。代理值的单位是 ELF 元数据字节。

## 复算

G-3 配置 SHA 为 `4f9f17e1e3aa7d97b4018c7925491502882c3c1b767735e7b8bb3df1b9d4d489`，同快照 OBS 依赖输入 repo.deps SHA 为 `812ec2f6966c8f80da98b8d626822068fc556da6b421313e1dec1f46c19bb0d0`。对原 spec 执行以下命令，将结果留在私有工作目录。SRPM 和已发布测试 RPM 内容分别置于私有 source 和 runtime 目录。

```sh
/usr/lib/build/expanddeps --dist "$PROJECT_CONFIG" --archpath armv7l \
  --depfile "$REPO_DEPS" "$SPEC"
python3 -B experiments/dynsym_rollout_g8_2026_12_17/preflight.py "$PACKAGE" \
  --index "$G2_INDEX" --details "$BASELINE_DETAILS" --rootfs "$BASELINE_ROOTFS" \
  --metadata "$G3_METADATA" --scratch "$G8_SCRATCH"
```

构建、QEMU、产品性能与内存收益均为 NOT_TESTED。
