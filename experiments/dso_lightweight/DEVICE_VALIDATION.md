# G0 后的 Session D 设备验收计划

现有 Idle G0 已完成。包级匹配验收及设备操作待准入和授权。沿用 [P0 设备计划](../quickbuild_image_validation/p0/device-validation-plan.md) 的设备独占、身份校验、原始取证和回滚要求。G0 采集可以与 Session D 共用身份和场景匹配的原始 Baseline 数据，候选替换属于后续独立授权的设备操作。

## 准入和顺序

1. 在匹配的 headed ARMv7l Baseline 上冻结设备、内核、镜像及包清单 SHA-256、loader/libc、页大小、业务配置、网络、蓝牙对端和工作负载。在已授权身份下确认 `smaps` 可读，留取稳定 idle 和对应业务状态的 G0 快照并登记覆盖率。确认具备可恢复的 Baseline、独占窗口及明确的场景成功条件。若匹配 G0 上目标 DSO 或宿主未出现，按场景记为未覆盖并补充经批准的业务场景。
2. 每个候选独立使用一个 Baseline 镜像和一份 A/B 清单。libpsl 使用归档中同名同版本的实验 A/B RPM，并对安装内容和映射路径核验 SHA-256。Bluetooth 当前归档为模块 ELF，待设备操作授权后采用可回滚的受控安装方式，仅在原 package payload 中切换模块文件。保持原 so 别名、依赖、所有者、权限和安全标签，确认实际映射的 `libtizen_common.so` 保持相同哈希。 [本地哈希与产物定位](ARTIFACTS.md)
3. 每个候选执行独立的 A/B 匹配轮次，优先按 ABBA 轮换，至少三个合格的重复窗口，覆盖重新启动后的固定点和业务稳态。共享 G0 的对应采集步骤和命名。预先固定计时起点、稳定等待时间、功能断言及噪声下限，记录 cache、温度、频率和背景负载。可用流程内重启取得进程冷启动，单独标注文件页缓存状态。
4. 每轮核验 boot ID、安装物和映射物哈希、实际进程启动时间、业务结果及设备状态。发现新增 loader 错误、ABI/功能/权限回退、崩溃、挂起或安全标签破坏立即停止该候选并按批准流程恢复 A。恢复后重新核验哈希、映射及功能。保留最后一次失败回执，执行另一候选前完成独立的 Baseline 身份确认。

## libpsl 业务矩阵

| 场景 | 功能与绑定验收 | 取证 |
| --- | --- | --- |
| `curl` 冷启动和实际 HTTP(S) 请求 | PSL 控制的 cookie 域拒绝/允许、重定向、TLS 证书通过及预期失败。ASCII、UTF-8、Punycode 和无 IDNA 支持状态与 A 一致。 | loader 及 maps 追踪 ICU、libm、libstdc++ 四项实际可达性。离线闭包为对照，记录设备额外引入者和何时首次出现。 |
| download-provider、inm-manager、pushd、tizen-action-plugin-launcher | 使用固定对端和测试数据执行下载、网络状态、测试 push 及 action 启动的成功与失败用例。验证重试、取消、错误码及服务稳定性。 | 逐进程观察两项 ICU 库是否仍映射，并记录新增 loader 模块、额外消费者与进程生命周期。 |
| 实际异常与取消清理 | 在支持这些行为的进程路径验证 C++ 异常传播、清理回调、线程取消。若缺少可执行生产路径，标记未覆盖，并留受控 harness 回执以量化差距。 | 用单独调试轮次核验三个 `__cxa_*` 弱符号在两个保留 DSO 中的 provider、顺序和调用结果。保留初始化和退出错误。 |

### libpsl 推广门槛：后加载 RTLD_LOCAL C++ 模块

在与 G0 分开的已批准功能轮次，让 `curl`、`download-provider` 或可复现同装载作用域的受控宿主先稳定启动，再以 `RTLD_LOCAL` 后加载 C++ 模块。A/B 复用相同模块与输入。覆盖模块内 catch、跨模块或 C 帧的异常传播、异常展开时的析构/清理，以及 `pthread_cancel` 强制展开、清理回调和 join。尽量触发 ARM EHABI pr0/pr1/pr2 路径并保存回执。

分别保留产品自然绑定和独立的 eager 对照，记录弱引用的实际 provider 或空绑定、首次解析与首次调用时点、异常是否到达预期 handler、清理顺序和退出结果。实物 ARM 重定位显示 `__cxa_call_unexpected` 为 `R_ARM_GLOB_DAT`，另两项为 `R_ARM_JUMP_SLOT`。检查后加载模块前后的差别，并区分 `RTLD_LOCAL` 与其他全局提供者遮蔽。若实际业务路径无法覆盖，要记录覆盖缺口。异常、线程取消、清理及弱绑定场景验证通过后才可推广 libpsl。 [重定位证据](image_potential/libpsl-ehabi-relocations.tsv)

## Bluetooth 业务矩阵

| 场景 | 功能与绑定验收 | 取证 |
| --- | --- | --- |
| 产品 WRT / Crosswalk / 实际 Web host | 从可用的产品入口触发 `XW_Initialize`、JS API 注册、实例、同步/异步消息、销毁和重新打开。验证 Core 及权限失败路径。 | 实际插件加载路径、范围及加载顺序。采用产品加载模式，隔离环境中 A/B 共有的 eager picojson 错误只作为对照。 |
| 实体蓝牙对端 | adapter 开关、经典发现、配对/取消、连接/断开/恢复、BLE 扫描、GATT 读写和通知订阅/取消订阅。覆盖无权限、不可达对端及超时。检查回调次数、顺序和错误码，重复生命周期。 | 记录对端硬件、固件、距离、权限、应用和服务日志。采集业务完成、模块常驻及卸载后的内存。 |
| 共载及 RTTI | 实际 host 可用时分别覆盖 Bluetooth-first 及 NNTrainer-first。记录 `std::type_info::operator==` 提供者、同类型/异类型实际结果和调用成功。若没有产品共载路径，可运行批准的受控探针对照并标明覆盖范围。 | 一并保存 运行时 loader 的调用和绑定回执、共载 DSO 的哈希、typeinfo、异常及退出日志。绑定差分与功能结果分别留档。 |

## 内存与接受条件

- 对每轮固定采集窗保存 `maps`、`smaps`、`smaps_rollup`、`stat` starttime、`status`、`exe` 和 boot ID。以 PID/starttime 关联进程，以设备号/inode/路径和 ELF 哈希关联文件映射，识别映射删除、PID 退出及权限缺口。
- 输出 libpsl、Bluetooth 和预期退出闭包的 DSO 各自的 PSS、Private Dirty、Shared Clean、SwapPss、代码映射 RSS 和映射进程数。按完整目标进程 cohort 与系统可见进程汇总 PSS，每个映射每轮只计一次。同时保存宿主进程、依赖 DSO 与完整工作负载的散列及波动，观察内存向别的映射或进程转移。
- 功能及安全验收以相同输入下的状态、结果、错误和稳定性为准。内存结果保留原始测量、每轮差值、中位数和离散程度。观测差异落在预定噪声范围内或受缺失覆盖、业务状态漂移影响时记为 INCONCLUSIVE。仅把实测配对结果用于 PSS 判定。
- 输出按包归档 `run-manifest`、原始快照和业务日志、`process-metrics.csv`、`mapping-metrics.csv`、绑定/兼容性矩阵、测量限制、回滚回执和候选处置。将 G0 与后续快照的原始路径附到同一设备测试记录。
