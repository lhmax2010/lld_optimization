# headed ARMv7l 真机 A/B 准入清单

本轮只准备清单，不连接、刷写或修改设备。目标是同一 RPi4 依次运行三张镜像，保持业务负载、版本、采集器和恢复流程一致。首次设备写入须另行明确授权，并先确认可信备份/恢复方式与设备空闲窗口。

## 必备镜像及身份

| Leg | QuickBuild | tar.gz SHA-256 | 用途 |
|---|---:|---|---|
| Parent Baseline | 1247737 | `3a47ea9c7ea05c3f9756ecd265694996a04cc52e23e269c1f0ff93f46c536207` | A |
| Guarded RELR | 1245047 | `834bfeea2ba42f26e15bd573282b0861dce05a77c804dd91f6c0397f3bb968a6` | B1 |
| Safe ICF | 1246356 | `643362c7a9939a2c9a32516f1223e22bf802b2feb638ea52c6871d682ddb8223` | B2 |

全部使用 headed ARMv7l。每一 leg 启动后先记录 `/etc/tizen-snapshot`、安装包 manifest、`/lib/ld-linux.so.3` 与 libc 哈希、内核/页大小和 boot ID；不匹配则停止该 leg。Guarded GC 1246354 无发布镜像，不进入设备 A/B。刷写前必须有镜像恢复介质、远程连通检查、故障退出和备份校验；不能原位替换系统库。

## 执行顺序与数据口径

1. 每个镜像稳定 Idle 后按 G0 方法采三轮 `/proc` 快照，先确认进程 cohort、设备负载及采集器开销。系统 PSS 采用进程 rollup 总和；共享映射 RSS 不作为独立物理节省量相加。
2. 对 RELR：在 geocoding 号码解析、LWE Web UI/JS、CoreCLR 工作负载和受控 nsjail 场景中分开采集目标 ELF 映射 PSS/RSS、Private Dirty、Shared Clean、SwapPss、loader CPU、minor/major faults 与加载时延。保存每轮原始数据和目标文件 SHA；冷/热缓存条件明确标注，不使用 `drop_caches`。
3. 对 Safe ICF：同业务场景采集代码执行映射 RSS/PSS，以及 `.data.rel.ro` 所在 VMA 与 RELRO 私有页；对 LWE、CoreCLR 重点核对 `.text` 驻留和异常/展开功能。`PT_LOAD` 静态页差不能作为设备 PSS 结果。
4. 保留启动、loader、ABI、业务功能、稳定性、安全负例；nsjail 的 namespace/seccomp/cgroup/Smack 必须各有授权的正负测试。任何崩溃、loader 错误、功能/安全失败或无法恢复，立即停止，不用体积收益抵消。
5. 使用交替顺序和相同的设备/镜像刷写与稳定流程。System PSS 是辅助系统指标，重点先看实际受影响文件的映射与业务加载。记录温度、CPU 频率、系统负载、缓存状态、采样开销和顺序；波动大时判 `INCONCLUSIVE`，不无限增加样本。

## 进入设备前的未决项

- LWE common-impl 的静态相对重定位目标数和 RELR 编码已通过，但有 1,180 项节内 offset/addend 语义不匹配。需让 linker/组件 owner 判断布局或输入漂移原因；正式业务 leg 前至少先做独立 loader 与功能 smoke。结果未知时不能给正式无回退 PASS。
- Profile URL 和若干 Base RPM 归档哈希不同；设备 A/B 需完整保留镜像/loader/包身份，不把所有系统总量差值自动归因于 RELR/ICF。
- 当前 G0 来自旧设备镜像；仅用于优先级与噪声参考，不构成三张新镜像的 Baseline 值。

本清单没有实际执行命令，因为未获设备部署授权；已有只读采集/分析脚本可沿用 `experiments/system_runtime_memory_hotspots/g0/run_20261203_root/` 与 `experiments/relr_device_pilot/`，正式执行前需将镜像身份和回滚操作固化为设备操作手册。
