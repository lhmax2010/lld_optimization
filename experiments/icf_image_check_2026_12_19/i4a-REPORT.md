# I‑4a 镜像 ICF 工具回归

**两项历史回归门槛均为 PASS。** 从 1247737 与 1246356 的原始镜像重新扫描，并用保存的调试 RPM 复算函数组和 EHABI 签名。镜像 SHA-256 与官方清单一致。[回归摘要](i4a-regression.json)

| 门槛 | 预期 | 实测 | 行差异 |
|---|---:|---:|---:|
| 配对 / 字节相同 / 有变化 / `.text` 变小 | 2,838 / 1,983 / 855 / 561 | 2,838 / 1,983 / 855 / 561 | 0 |
| LWE common-impl 组数 / 函数名 | 994 / 6,863 | 994 / 6,863 | 0 |
| LWE common-impl SAME / DIFFERENT / UNPARSEABLE | 959 / 35 / 0 | 959 / 35 / 0 | 0 |
| LWE common-impl generic-personality DIFFERENT | 0 | 0 | 0 |

首轮误选早期 P0 Baseline 的调试 RPM，debuglink CRC 匹配将它拒绝。更换为 1247737 同镜像留存的 RPM 后通过。两个 RPM 的其他调试成员覆盖了额外 7 个变化 ELF，找到 8 个新地址组，均为 SAME。历史回归共覆盖 8/855 个变化 ELF。

**下载预演 PASS。** Unified `20261214.135307` 的仓库元数据为 5/5 个样本找到 2 个 RPM，分别是 GStreamer 和 LWE common 的 ARMv7l debuginfo。计划共 31,810,052 B，实际下载 0 个 RPM。计划包含仓库元数据和拟下载 RPM 的 SHA，正式使用前仍需由镜像 debuglink 校验。[下载计划](i4a-debuginfo-dry-run.json)

**链接器检查实现已验证，历史两个 Base 的身份检查为 BLOCKED。** 两个历史 Base 的 repomd URL 返回 404。在仍在线的 Base `20261214.053108` 上，打包链接器与 x86_64 LLVM RPM 内链接器的 `.text` SHA 相同。LLVM VCS 为 `67192b4ef0f409fe1853cb4f503f40ac4acebda0`。该对照独立于历史镜像回归。[身份检查证据](i4a-linker-smoke.json)

共 7 个 Python 文件、1,124 行。历史规模预留至少 8 GiB。调试覆盖较广时，以 30 GiB 起步并按计划中的 RPM 和解压成员大小增配。[操作手册](../../tools/icf_image_check/README.md)
