# 最小实施方案（2026-12-02）

现阶段只有一个目标进入**受控包级筛选**：gRPC 共享库的符号绑定。第二项 Chromium 重定位目标页仅进入**节级可行性核查**，不承诺改 LLD。两项都不全局启用参数、不降低 RELRO/NOW/隔离等安全属性。

## 1. gRPC：目标级 `-Bsymbolic-non-weak-functions` 筛选

输入证据：旧镜像 `/usr/lib/libgrpc.so.51.0.0` 的动态符号表 398,224 B、`.dynstr` 3,592,789 B、动态重定位 302,928 B、27 个相对重定位目标页和 46 个可写文件页。已有日志 `evidence/logs/grpc.buildlog.txt.gz`，但完整可重链对象/依赖身份尚未固定。该选项是 LLD 22.1.8 原生功能；针对 DSO 内定义的强函数，可能减少经 PLT/GOT 的间接绑定、可触达符号元数据和动态重定位。它不会凭空消除仍需写入的指针页，也可能改变符号插桩/覆盖语义，收益未知。

前置条件：恢复准确最终 LLD argv、源/对象/依赖/版本、目标消费者与 plugin/override 使用；判定已有 RELR 状态。缺任何一项则不重链。

实验：同输入串行重链 Baseline 与只增加该参数的 Candidate；保持现有 RELR、GC、ICF、LTO、page size、strip、RPM 压缩不变。保存 argv、map、时间/RSS、ELF/RPM。比较 `DT_NEEDED`、SONAME、版本化导出、GNU_RELRO、BIND_NOW、GNU_STACK、W^X、textrel、PLT/GOT/REL/RELR、文件映射页、目标页。对 libgrpc 已知消费者做加载、`dlsym`/插件、弱符号、替换符号和正常/异常功能回归；有可信设备环境后采多进程 PSS/Private Dirty 与文件映射归属。

停止条件：任何预期外 ABI/插桩/安全语义变化；动态表/PLT/GOT 的独立页数未减少且真实设备驻留无改善；或构建输入不可复现。此方案尚不是已批准的产品变更。

## 2. Chromium：COW clustering 的节级证伪

旧镜像 Chromium 的 1,133 个相对重定位目标页与 1,143 个可写文件页说明几乎每个可写文件页已有重定位。仅按目标数量的 318 页理论上界极松；QuickBuild Candidate 的版本/RELR 状态不同，不能与旧镜像做纯布局 A/B。

先获取**同一 Chromium 构建**的最终 LLD argv、完整 `--Map`、输入节/重定位目标身份、目标设备上实际多进程映射和 smaps。用本目录的节级算法求不可拆输入节打包下界，并区分 `.got`/TLS/RELRO、页边界、对齐和其他符号型重定位。若仍有至少可测的可写页，才在相同输入中比较单一目标级布局方案；不得先给全局 Writer 加规则。

停止条件：完整映射/Link Map 缺失；节级上界 ≤ 2 个 4 KiB 页/进程或落在设备重复测量噪声内；任何 W^X/RELRO/ASLR/异常展开回退。当前为**证据采集候选**，源码修改 BLOCKED。
