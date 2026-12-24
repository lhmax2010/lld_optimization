# E‑1b · QB 1266117 依赖展开复核

**用公开仓库复现不出 QB 的报错。** 沿用原 SRPM（SHA `d655b064…`）、GBS 2.1.1 和 E‑1 隔离入口。输入为 Base `20261219.095110` 与 Unified `20261214.135307`，project config 取自 Unified repomd 指向的 `build.conf.gz`。ARMv7l 在完整公开元数据及 SHA 校验后的本地仓库中选择相同的 265 个 RPM，实际 GBS 安装清单也一致。[ARMv7l 输入与解析](e1b-preflight.json) · [RPM 来源与 SHA](e1b-armv7l-inputs.csv)

| 架构 | 1266117 公开状态 | 本机依赖展开 | 本机 `%check` |
|---|---|---|---|
| armv7l | `status="F" reason="Expansion Error"` | PASS，265 项，GBS exit 0 | 1,617 通过、0 失败 |
| aarch64 | 同上 | PASS，265 项 | NOT_TESTED |
| x86_64 | 同上 | PASS，266 项 | NOT_TESTED |

三个架构均无依赖报错。解析器仅输出 `Warning: spec file parser line 132: can't expand %(...)`。QB 未发布单包日志，缺失或歧义的依赖项及真实报错原文仍为 **UNKNOWN**。[构建摘要](e1b-check.json) · [两架构只读解析](e1b-other-arches.json)

| Unified 发布版本 | 模式 | `build.xml` Base |
|---|---|---|
| `20261223.120505` | QB Partial，参考 1214 | `20261219.095110` |
| `20261214.135307` | 官方 | `20261214.053108` |
| `20261222.074058` | QB 1264870 Unified Full | `20261219.095110` |

三个 `build.xml` 均列出 standard 的 `repos/standard/{packages,debug,source}`，各自 URL 随快照变化。解压后的 `build.conf` 均为 `4f9f17e1e3aa7d97b4018c7925491502882c3c1b767735e7b8bb3df1b9d4d489`。PM 已核实 Partial 发布复用了 1214 的 enlightenment RPM。公开字段和本机结果无法解释 QB Partial worker 的失败，具体归因需要 worker 的展开日志与实际仓库清单。[公开配置对照](e1b-partial-public.json)

**仅在恢复 ICF 镜像验证时采用方案 (b)。** Project 填 `Tizen-Unified-Toolchain`，Build Type 填 `Full`，Source 填 `Ref. Snapshot`，Unified Ref 填 `tizen-unified-toolchain_20261214.135307`，Base Snapshot 填 `tizen-base-toolchain_20261219.095110`（LLVM `ad5c49d7`），Target 选 `standard`，架构及镜像选 `tizen-headed-armv7l`。保留 enlightenment `f0718da8`，软件包覆盖留空。该配置可在同一轮取得 B 组镜像和第二次 QB `%check`；本轮依 PM 记录保留暂停状态。
