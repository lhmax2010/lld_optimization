# 运行时内存热点清单

以下为 2026-11-20 headed ARMv7l 清单的**静态筛选**，不是实际常驻进程列表。动态重定位元数据页是 ELF 地址空间中该节覆盖的文件页上界；是否被装入/PSS 分摊需设备 smaps 证实。可写文件页与相对重定位目标页分别计数，两个计数不能相减得到可减 Private Dirty。

| ELF | 动态重定位 B | 元数据页上界 | 相对目标页 | 可写文件页 | 字节密度可减页上界 | 使用证据 |
|---|---:|---:|---:|---:|---:|---|
| `/usr/share/chromium-efl/lib/libchromium-impl.so` | 265,968 | 66 | 1133 | 1143 | 318 | 仅静态；实际进程数 UNKNOWN |
| `/usr/lib/libgrpc.so.51.0.0` | 302,928 | 76 | 27 | 46 | 20 | 仅静态；实际进程数 UNKNOWN |
| `/usr/lib/libcrypto.so.3` | 181,312 | 45 | 57 | 57 | 35 | 仅静态；实际进程数 UNKNOWN |
| `/usr/lib/libpipewire-0.3.so.0.1600.0` | 77,280 | 21 | 36 | 36 | 26 | 仅静态；实际进程数 UNKNOWN |
| `/usr/lib/libgeocoding.so.7.0` | 3,099,336 | 758 | 381 | 381 | 2 | 单进程加载 Pilot 已测 |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so` | 168,480 | 43 | 47 | 50 | 26 | 仅静态；实际进程数 UNKNOWN |
| `/usr/share/chromium-efl/lib/libv8.so` | 91,992 | 24 | 43 | 60 | 20 | 仅静态；实际进程数 UNKNOWN |
| `/usr/apps/org.tizen.homescreen/lib/libflutter_engine.so` | 286,536 | 71 | 52 | 52 | 17 | 仅静态；实际进程数 UNKNOWN |
| `/usr/lib/libc.so.6` | 9,384 | 3 | 3 | 3 | 1 | 仅静态；实际进程数 UNKNOWN |
| `/usr/lib/libdbus-1.so.3.19.13` | 5,704 | 3 | 2 | 2 | 1 | 仅静态；实际进程数 UNKNOWN |

若同一 inode 被 N 个进程映射，清洁文件页的 PSS 约按共享映射分摊；Private Dirty 通常按每进程复制页计算。N、触达率、缓存/回收、共享映射归属均未知，不能把“每进程理论页数 × N”称作系统 PSS 收益。

排序依据优先考虑可重建、实际装载证据、目标页密度和元数据页，而非 ELF 文件总大小。Chromium 虽最大，但 1,133/1,143 个可写文件页已含相对目标，且 QuickBuild 候选换了源码/RELR 状态；需要同一构建的 Link Map 和运行时映射才能继续。libcrypto、pipewire、geocoding 的对应比例也已接近满载，COW 聚类空间小。gRPC 还有高符号型重定位/动态符号元数据，但多进程加载和可减少驻留页未证实。
