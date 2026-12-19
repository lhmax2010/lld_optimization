# Y‑1 · 动态导出白名单重放

**PASS。** 五个包的输入齐全，留存的构建树和解包产物可直接使用。G‑2 的 2,837 个镜像 ELF 及 D‑13 的 2,808 个编号 ELF 均核对了逐文件 SHA。原生成所用 spec、gRPC execve 跟踪和 G‑9 的 TFLite 归档及提供者 RPM 也通过已记录 SHA 核验。此前没有独立摘要的中间 ELF 在本轮登记实测 SHA，清单标为 `PRESENT_NEW_SHA`。[输入清单](y1-inventory.json)

| 包 | 原生成使用的留存输入 | 发布版一致 | 独立重复一致 |
|---|---|---:|---:|
| gRPC | D‑10 的 23 个运行时 DSO、45 条链接跟踪及 30 个存在的链接输出，D‑11 镜像消费者、D‑13 编号镜像 ELF | 1/1 | 1/1 |
| inference-engine-tflite | 已通过发布对照的 Baseline DSO、G‑2 镜像索引、interface 加载器源码 | 1/1 | 1/1 |
| nnfw | 三个后端、16 个原构建 ELF、G‑2 索引、后端加载器源码 | 3/3 | 3/3 |
| webapi-plugins | common profile 的已解包插件、46 个链接输出、GYP 的 Ninja 图、G‑2 索引和加载器证据 | 40/40 | 40/40 |
| nnstreamer | 102 个 Baseline ARM payload ELF、356 个 Meson 构建 ARM ELF、Ninja 图、G‑2 索引、冻结的 TFLite 归档及 GModule 入口依据 | 1/1 | 1/1 |

统一工具 **391 行、5 份配置**。LLVM 与 GNU 对局部 RTTI 和 libstdc++ 调用辅助模板的展示差异通过通用类型归一化保留 gRPC 原 D‑2 判据。最终 D‑13 map 仍使用文件名 `d10-allowlist.map`，SHA-256 为 `530ddfe2a52b0addbd9ffe59a33aae2efc16b9b0a7c23345ca3c81ffe9cd0b5d`。[工具与命令](../../tools/dynsym_allowlist/README.md)

两次独立输出分别与发布清单、彼此逐字节比较。**46/46** 匹配发布 map，**46/46** 独立重复一致，五份执行摘要也一致。原始执行摘要保留 llvm-readelf 调用路径及逐输入 SHA。提交的摘要保留目标名、计数和聚合 SHA。[逐 map 对比](y1-comparison.csv) · [脱敏摘要](y1-summary.json)
