# E‑1 · Enlightenment `%check` 复现结果

**复现门槛 FAIL。** 使用 B 组 Base `20261219.095110`、Unified `20261222.074058` 和原版 `enlightenment-0.20.0-tz11_5.1.1` SRPM，隔离 GBS 构建一次。265/265 个 ARMv7l 依赖 NVR 与 B 组公开日志一致，所有冻结 RPM 的 SHA-256 均经快照元数据核验。本机 `%check` 成功，主套件 **1,617 通过、0 失败**，公开日志的 47 个失败未复现。构建树及 Meson/Ninja 输入已保留。[冻结 SRPM 和配置](e1-freeze-summary.json) · [依赖及 SHA](e1-frozen-inputs.csv) · [本机执行及失败列表](e1-reproduction.json)

用户日志与 B 组公开日志的 47 个失败名称完全相同。首个失败位于 `tests/tc-e_profile_capture.cpp:746`，`status.count` 为 4，期望 3。本机 `enlightenment-tests` 实际经 B 组加速 `/emul/usr/bin/lld` 链接，最终 argv 无显式 `--icf` 选项。加速链接器 SHA-256 为 `c141a36421489503d06546d499bf5831f948d2ca40421c3a9253885541bf029d`，目标 LLVM RPM 的 VCS 为 `ad5c49d75026de0e8d8276be05f6ce58b4f70700`。[公开 URL 与 SHA](e1-public-inputs.csv) · [日志对照](e1-log-baseline.json)

| 对照 | 通过 | 失败 | 状态 |
|---|---:|---:|---|
| QB B 组 | 1,570 | 47 | 用户日志与公开日志一致 |
| 本机 B 组 GBS | 1,617 | 0 | 本机完成，失败集合不同 |
| a：B 链接器加 `--icf=none` | — | — | NOT_TESTED |
| b：L0 | — | — | NOT_TESTED |
| c：L1 | — | — | NOT_TESTED |
| d：L2 | — | — | NOT_TESTED |
| 官方快照对 | 1,617 | 0 | 公开日志，本机官方重建和交叉对照 NOT_TESTED |

**根因和归类 UNKNOWN。** 本机结果证明这组失败在当前复现环境未出现，无法区分 Safe ICF、工具链基线和执行环境的作用。现有证据不足以选定 LLD 修复、包级关 ICF 或组件源码改动。建议先取得 QB 失败构建的留存对象、最终链接命令和测试环境，再对同一批对象做四路重链。[脚本与公开输入](e1-build.sh)
