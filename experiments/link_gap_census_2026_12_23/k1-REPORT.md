# K‑1 · 官方 headed ARMv7l 链接缺口普查

**覆盖计数门槛 PASS。** 20261214.135307 镜像和清单均通过官方 SHA-256 校验。rootfs 2,837 个、system-data 1 个，合计 2,838 个 ELF／634,528,708 B。含 2,059 个 DSO、777 个可执行文件、2 个调试副本，内核模块 0。全部落实到 RPM，其中 11 个镜像改名或 TPK 展开的文件通过发布 RPM 成员 SHA 认领。所需包日志 527 份可读，8 个源码包无公开成功日志入口。[输入和范围](k1-summary.json)

| 链接器 | ELF／占比 | ELF 字节 |
|---|---:|---:|
| LLD‑22.1.8 | 2,193／77.27% | 327,208,688 |
| LLD-other（22.0.0） | 15／0.53% | 157,245,508 |
| GNU ld | 286／10.08% | 21,665,956 |
| gold／其他 writer | 0／0% | 0 |
| 预编译，原链接器未知 | 5／0.18% | 25,169,220 |
| 未知 | 339／11.95% | 103,239,336 |

IMG‑1209 的 LLD 为 2,637／3,200（82.41%，差 −5.13 个百分点）。旧分母含 199 个 ramdisk 记录和重复路径，rootfs／system-data 规范化后为 2,834。未知从旧 243（7.59%）到 339（差 +4.35 个百分点），其中 295 个新清单 ELF 没有同 SHA 的旧记录可供复用。GNU ld 在旧规范化分母也是 286，旧总分母为 304。仅有布局特征的 ELF 留在 UNKNOWN。22.1.8 为发布目标上的版本归类，逐目标链接器可执行文件 SHA 为 NOT_TESTED。[覆盖率与版本](k1-linker-coverage.csv)

| LLD‑22.1.8 覆盖外原因 | ELF／源码包 | ELF 字节 | RELR 表潜力 |
|---|---:|---:|---:|
| 有意保留其他工具链 | 286／2 | 14,532,936 | 43,800 B |
| 包固定其他链接器，已证实 | 0／0 | 0 | 0 B |
| 预编译 TPK | 5／1 | 25,169,220 | 303,104 B |
| 厂商工具链 | 15／1 | 157,245,508 | 7,716,964 B |
| 原因未知 | 339／61 | 110,372,356 | 2,913,504 B |

glibc 选择 GNU ld 见 `glibc.buildlog.txt:550`。Homescreen 安装 TPK 见 `org.tizen.homescreen.buildlog.txt:220`。Chromium 的 GN LLD 选择见 `chromium-efl.buildlog.txt:1763`，15 个厂商版本由同 SHA 标记确认，`libchromium-ewk.so` 版本仍未知。普通相对重定位表 11,265,352 B，同样偏移编码并回读为 287,980 B。该估算只含表项。ICF 潜力为 NOT_TESTED。[原因与 RELR 汇总](k1-non-lld-reasons.csv)

| LLD 默认参数缺口 | ELF／源码包 | 静态可回收 |
|---|---:|---:|
| 64 KiB PT_LOAD 对齐 | 316／96 | 0 B |
| DT_NEEDED 无直接版本化符号匹配 | 646／183 | 920 条边，体积未估 |
| SysV `.hash` | 49／20 | 48,792 B，均另有 `.gnu.hash` |
| 无 PT_GNU_RELRO | 0／0 | — |
| 明确链接命令未见 GC | 145／62 | NOT_TESTED |
| 可见编译命令缺 function/data sections | 各 142／14 | NOT_TESTED |
| LDFLAGS 覆盖或丢失 | 22／5 | NOT_TESTED |

316 个高对齐 ELF 未发现可归于对齐的文件填充。920 条边均涉及初始化代码，913 条的传递闭包存在匹配符号。移除安全性未测。GC 审视范围为 1,003 个具有可读最终 argv 的 ELF。编译缺口按源码包的 LLD cohort 计。覆盖见 `dbus.buildlog.txt:387`、`libphonenumber.buildlog.txt:343`、`sqlcipher.buildlog.txt:240`、`zlib.buildlog.txt:373`、`bluetooth-frwk.buildlog.txt:804`。[缺口汇总](k1-flag-gaps.csv) · [按包排名](k1-packages.csv)

**后续 A/B 前十。** 先验证 dbus、libphonenumber、sqlcipher、zlib 的 LDFLAGS 合并，体积待测。再验证双哈希的 libtdm 6,336 B、libmm-player 5,400 B、tzsh 4,272 B、libtbm 3,432 B、libmedia-service 3,352 B、libwayland-tbm 3,336 B。数值为表项毛字节。每包先核验原版复建与官方 RPM 的身份。本轮未做包级 A/B、运行时、PSS 或压缩收益验证。[候选、owner 和改动](k1-top10.csv)
