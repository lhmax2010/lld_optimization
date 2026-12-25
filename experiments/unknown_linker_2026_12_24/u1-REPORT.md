# U-1 · K-1 未知链接器归因

**PARTIAL。** 339 个 ELF 全部入表，325 个有归类证据，14 个仍未知。范围为官方 headed ARMv7l 20261214.135307，固定 K-1 分母 **2,838 个 ELF、634,528,708 B**。从对应 Base/Unified 快照流式核验 68 个 debuginfo RPM（286,007,198 B），无超过 1 GB 的入选包。匹配 289 个 ELF，其中 14 个 build-ID 匹配，275 个无 build-ID，使用同版本同 VCS 的 `.gnu_debuglink` 名字和 CRC32；281 个匹配项有明确链接器标记。其余核查日志和 spec，编译器名和布局均未单独作为链接器证明。[公开输入 URL 和 SHA](u1-inputs.json)

| U-1 类别 | ELF 个数 | ELF 字节 | RELR 静态潜力 B |
|---|---:|---:|---:|
| ours-LLD-22.1.8 | 289 | 44,122,756 | 1,969,456 |
| GNU-ld | 6 | 5,248,592 | 2,084 |
| prebuilt-blob | 29 | 30,750,856 | 902,928 |
| other-LLD（厂商 22.0.0） | 1 | 191,744 | 24 |
| still-unknown | 14 | 22,925,388 | 28,512 |
| **合计** | **339** | **103,239,336** | **2,903,004** |

我方 LLD 全镜像覆盖率按数量从 **77.27%（2,193）升至 87.46%（2,482）**，按 ELF 字节从 **51.57% 升至 58.52%**。补充证据包括 PAM 的 Meson linker 和目标命令、nnfw 同 SHA 的 G-4 LLD trace、GCC 的 collect-ld 和最终链接。GNU-ld 另含两个 glibc 压缩调试副本。预编译项记录直接拷贝路径或源码归档与安装行，27 项的归档内子目录未出现在日志中。[全镜像覆盖率](u1-coverage.csv)

- **Guarded RELR 上界 1,807,444 B／128 个 ELF。** 匹配我方 LLD、ARM32LE DSO、直接依赖兼容 libc 等静态可见条件。前三为 lightweight-web-engine **1,238,688 B**、openssl3 **196,188 B**、openssl1.1 **77,200 B**。链接脚本、显式选项等完整 argv 条件仍需重链核实。
- **上界之外 1,095,560 B。** 前三为 org.tizen.tts-engine-default **842,924 B**、util-linux **49,024 B**、openssl3 **45,432 B**。其中 162,012 B 是我方 LLD 的可执行文件等 Guard 排除项，28,512 B 仍未确认归属。已证实由其他 owner 处理的 **905,036 B**，前三为 TTS **842,924 B**、STT **43,644 B**、VC **5,152 B**。以上为重定位表字节，未测重链后 ELF、RPM 或驻留内存。

**对账。** `2,903,004 B` 来自 `linker_class=unknown`，是本轮正确分母。K-1 的 `2,913,504 B` 来自另一个同为 339 行的 `reason=unknown` 分组：以 4 个已知 GNU-ld 的 nntrainer ELF（12,584 B）换入 4 个原因已知但链接器当时未知的 GCC ELF（2,084 B），净多 **10,500 B**。本轮没有修改 K-1。

**仍未知。** e2fsprogs 4、libjpeg-turbo 2、OpenBLAS 2、toybox 1、pkg-config 1、yaca 1、stt/tts/voice-control 各 1。主要缺口是缺少匹配调试身份，或日志只展示驱动程序、配置测试或安装命令。[完整汇总](u1-summary.json)
