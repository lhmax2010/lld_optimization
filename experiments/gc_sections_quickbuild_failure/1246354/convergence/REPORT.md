# GC Sections QuickBuild 构建失败：收敛验证

## 结论与重试决策

**QuickBuild 1246354 的 enlightenment AArch64 包失败于 `%check` 中的一个 trace 字符串断言；本地与已发布补丁对应的 Guarded GC 新默认路径不可能作用于该 AArch64 链接。** 1246357 的同架构 Baseline 中同一测试通过。两版 enlightenment source RPM 的 VCS 与完整 payload 完全相同，导出的 CFLAGS、CXXFLAGS、LDFLAGS 字符串也相同，但基础仓库快照不同、265 个依赖中有 **105 个 NEVR 改变**，且 LLVM VCS 不同。因此 Baseline/Candidate 不是只差 Guarded GC 的严格 A/B。

源代码给出一个具体的失败机制：测试用两次 `nanosleep(50 µs)` 制造 no-op span，要求它们在 trace 中合并为 `"streak":2`；采集器只合并**实际耗时小于 1 ms** 的单次 span。只要一次 span 因调度或 QEMU 延迟达到 1 ms，两个 pass 仍可被 summary 统计为 2，但 trace 不会有 `streak:2`。Candidate 只有该断言失败，且该测试耗时 54 ms；Baseline 通过，耗时 10 ms。**这是与证据相符的时序敏感机制，不是已测得的失败当次 span 时长。** 未保存失败当次原始 trace，也未取得失败包的测试二进制，故确定性/偶发性仍为 UNKNOWN。

**建议：允许仅重试 1246354 的 enlightenment AArch64 失败包，优先在相同输入下限时重复该单项用例并保留 trace；暂不直接重新启动整个 GC QuickBuild。** 若包级重试和完整 `%check` 通过，再恢复镜像流程；若重复失败，先保存 `streak` 实际值、两个 span 的时长和最终链接命令。无需修改 LLVM Gerrit、跳过测试或全局关闭 GC。

## 对照身份与测试结果

| 项目 | Baseline 1246357 | GC Candidate 1246354 | 判断 |
|---|---|---|---|
| QuickBuild | 成功 | 失败 | [Baseline](https://quickbuild.tizen.org/build/1246357/overview)，[Candidate](https://quickbuild.tizen.org/build/1246354/overview) |
| AArch64 enlightenment 包 | `0.20.0-tz11_5.1.1` | 相同 | 两份日志均为 AArch64 |
| enlightenment VCS | `f0718da8a08410cce772a9c2e034194c6896e69f` | 相同 | source RPM header |
| source RPM 外层 SHA-256 | `d655b064673f08ddeee7c69b8b4fb40236db0c93686f1d963ed4574833ccffa0` | `4e171d4ca54e0d74698ca95ef70c01df50c4930c3233104edfd6cea2bcacb558` | 外层元数据不同 |
| source RPM payload SHA-256 | `7fcbd25e73ae0eff38a1807d2180b168be4eee2b03b22287fe5c393582acdbe5` | 相同 | 源归档、spec、配置内容一致 |
| 源 tarball SHA-256 | `777d98a11c03a3b53ca6675f3e527321a077d4d91bcaedba8c47c9ea0ccb3538` | 相同 | 从一致 payload 提取 |
| `SNAPSHOT_NUM` | `20261127.023012` | 相同 | QuickBuild Variables |
| QuickBuild 修改包清单 | SHA-256 `4be51275ada33979ae008fcb77377460433bdf0b110429c38b47260a923b093c` | 相同 | QuickBuild Variables 中 `BUILD_PKG_LIST_MODIFY` |
| Base Toolchain snapshot | `20261127.122133` | `20261202.015542` | 不同 |
| LLVM RPM / VCS | `22.1.8-2.3` / `de305f2c4de2721c7aeb5a677cd0ee32c3be505c` | `22.1.8-3.1` / `83fc3e2a800afcbf298ecf13e870a3a74dc546e9` | Baseline LLVM VCS 也不等于 GC 提交的父提交 `2c661e1c...` |
| `/usr/bin/ld.lld` | 指向 RPM 内 `/usr/bin/lld`，SHA-256 `f77617edbea5cd9118bf923286f066ee5353bf36f85c42ecb132dfd4be78e9d1` | 指向 RPM 内 `/usr/bin/lld`，SHA-256 `934fa13977bccf17304b30e2f8b70a8de4dc1cd06220c611b16ddb11d0bcc024` | 二进制内容不同；来自已发布 RPM |
| 编译/链接环境标志 | CFLAGS、CXXFLAGS、LDFLAGS 字符串逐项相同，含 `-Wl,--gc-sections` | 相同 | 目标级 Meson 定义也含相同 `link_args`；仍缺最终 argv |
| 构建根依赖 | 265 个包 | 265 个包 | 包名集合相同，105 个 NEVR 不同；详见 `dependency-nevr-diff.csv` |
| 目标测试 | PASS，10 ms | FAIL，54 ms | 两版均运行 1,617 项；Candidate 仅该项失败 |

Baseline 完整日志来自 [官方 succeeded 日志](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261202.093440/builddata/buildlogs/standard/aarch64/succeeded/enlightenment.buildlog.txt)，SHA-256 `43d83a11fe51940836f287aa6875e78b11f5583a7b5b45b236b23042448095fd`。Candidate 完整日志来自 [官方 failed 日志](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261202.093300/builddata/buildlogs/standard/aarch64/failed/enlightenment.buildlog.txt)，SHA-256 `eb60b3e0c682b41b6e1d3bfd7b53cecd35c9fe0927493bedabcfc52667ed45f8`。原先用户提供的 `logs/enlightment.log` 与官方 Candidate 日志正文一致，仅缺末尾换行；未改动该原始文件。

Baseline 日志 4720–4721 行记录用例通过，7521–7522 行记录 1,617 项全通过。Candidate 日志 4779–4783 行显示 `tests/tc-e_profile_summary.cpp:801` 的唯一断言失败，7583–7591 行显示 1,616 通过、1 失败及 `%check` 退出。两版 Meson 均识别 `aarch64-tizen-linux-gnu-clang[++]` 和 `ld.lld 22.1.8`。已发布 LLVM RPM 的 VCS 标记证明 Candidate 打包了 Guarded GC 提交；但**没有最终链接进程的 `execve` 或 `build.ninja`，不能证明该测试目标调用时的精确路径、完整 argv、响应文件或 GC 删除清单**。

## trace 生成与失败机制

从两版相同的 source RPM 提取源代码后：

1. `tests/tc-e_profile_summary.cpp:733–739` 连续执行两次 `E_PROFILE_SPAN_LOOP_WORK`，每次 `tc_sleep_us(50)`，结束时标记 `E_PROFILE_STATE_NOT_EXECUTED`。
2. `tests/tc-main.h:60–64` 中 `tc_sleep_us` 调用 `nanosleep`；50 µs 是请求睡眠时间，不能保证实际墙钟耗时小于 1 ms。
3. `src/bin/debug/e_profile_capture.c:186,350–390` 仅在单次 span 的实际 `record.value < 1,000,000 ns` 且满足 no-op 条件时合并，合并后通过 `record.related_id++` 记录 streak。若一次 span 达到阈值，会单独存储，不加入 streak。
4. `src/bin/debug/e_profile_summary_json.c:504–548` 对 `NOT_EXECUTED` span 以 `related_id` 写出 `"validity":"not_executed","streak":N`。
5. 测试 `tc-e_profile_summary.cpp:770–801` 先检查 summary 中 `noop_passes == 2`，后要求 trace 中精确出现 `streak:2`。Candidate 只有后者失败，符合“两个 pass 存在，但至少一个未合并”的路径。

这是一条**可验证的机制推断**。实际失败 trace 未在 buildlog 中打印，因此还不能排除记录被其他事件刷新、环境变化或不同 LLVM 代码生成等原因。单次 54 ms 对 10 ms 的差异支持“本次调度更慢”的可能性，但不是对两个 no-op span 的直接计时。

## Guarded GC 因果检查

Candidate LLVM RPM header 的 VCS 是 `83fc3e2a800afcbf298ecf13e870a3a74dc546e9`，与本地保存的补丁提交一致。该补丁在 `lld/ELF/Driver.cpp` 只对 `EM_ARM && ELF32LEKind` 的普通最终链接、且**没有显式 `--gc-sections` / `--no-gc-sections`** 时开启默认 GC。本目标是 AArch64；两份日志都在 Meson setup 前导出相同的 `-Wl,--gc-sections`，相同源树的 `tests/meson.build:545–585` 还为 `enlightenment-tests` 目标级指定 `link_args: ['-Wl,--gc-sections']`。因此本次失败**不是该补丁新增默认 GC 路径的直接 side effect**。AArch64 构建中原有显式 GC 的运行时影响、其他 LLVM 提交差异及依赖快照差异不能凭现有日志完全排除。

测试用例没有出现 `undefined symbol`、discarded section、`__start/__stop`、`KEEP` 或重定位错误；它运行到 trace 内容检查。当前证据不支持针对 linker script、`SHF_GNU_RETAIN` 或注册节修改 LLD。若包级重试后确有稳定差异，应先获取失败目标实际链接 argv 与 link map，再决定目标级修复。

## 复现状态、最小下一步

本轮没有重跑 AArch64 测试：失败包在 `%check` 退出，快照没有发布该测试二进制；构建日志只含 Ninja 简要目标行，未保留可本机读取的 `build.ninja`/响应文件。为了“只复现该测试”，最小可执行方案是在 **1246354 相同源码和依赖的隔离包构建根** 中保留测试二进制，执行有界的 `timeout 60s enlightenment-tests --gtest_filter=EProfileSummary.DirectPresentationSlowFrameRootCauseAndTraceExport --gtest_repeat=20`，逐次保存退出码、耗时、两个 no-op span 的 `record.value` 和 trace 原文。不要用单次重跑通过宣称不存在问题。

同时在该构建根运行只读 `ninja -C builddir -t commands tests/enlightenment-tests`，保存该目标所有完整命令及可能的 `@response` 文件；记录 `readlink -f /usr/bin/ld.lld`、`sha256sum /usr/bin/lld`。如果测试偶发失败且失败时某个 span ≥1 ms，就能将断言失配归因于测试依赖实际时间阈值。若每次稳定失败且两个 span 都 <1 ms，则继续检查捕获器 flush 事件、trace 字段及工具链差异；不能直接重启完整镜像构建。

**判定：Guarded GC 新默认分支直接导致该 AArch64 失败 = 排除；失败当次的精确时序原因 = UNKNOWN；包级重试 = 建议；完整 GC QuickBuild 重启 = 待包级 `%check` 通过。**

## 证据命令与文件

```bash
rpm -qp --qf 'VCS=%{VCS}\n' convergence/{baseline,candidate}-llvm-*.aarch64.rpm
rpm2cpio convergence/candidate-llvm-22.1.8-3.1.aarch64.rpm | cpio -i --to-stdout --quiet ./usr/bin/lld | sha256sum
for n in baseline candidate; do rpm2cpio "convergence/${n}-enlightenment.src.rpm" | sha256sum; done
rg -n 'DirectPresentationSlowFrameRootCauseAndTraceExport|LDFLAGS=|ld.lld' convergence/*-enlightenment.buildlog.txt
rg -n 'E_PROFILE_CAPTURE_NOOP_COALESCE_MAX_NS|related_id\+\+|streak' convergence/source_tree/enlightenment-0.20.0/src/bin/debug/e_profile_capture.c convergence/source_tree/enlightenment-0.20.0/src/bin/debug/e_profile_summary_json.c
```

下载的原始日志与 RPM、依赖差异 CSV 和提取出的相关源码均保存在本目录；`SHA256SUMS` 记录文件身份。没有保存 QuickBuild 会话凭据，也没有修改既有 LLVM Gerrit 或旧调查报告。
