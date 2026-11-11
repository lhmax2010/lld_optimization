# QB 1224986：GCC Base sandbox 提交兼容性分析

采集/审查日期：2026-11-11 13:59:52 CST。工作目录：`/home/linhao/lss/qb1224986`。只读读取 QB、公开快照和固定 revision 源码；没有修改 Git 仓库，没有触发构建或变更 QB 状态。候选修复仅为本文方案。

结论：实际 failed/ 目录有 **22 条日志、8 个包名**，依赖无法解析 **0**。pam、tiff 的错误直接落在提交新增的 RPM 条件表达式上，判为“我们引起”（6 个架构实例）；GCC 五个包及 glibc 确认为 RPM 宏递归，提交中存在可复现的宏兼容缺陷，但本轮完整宏环境/同环境回退对照未获取，严格归因保留“无法判断”（16 个实例）。没有证据可将任何一个判为“原本就失败”。这不是 22 个链接器错误。统计来源见第 1、2 节。

预防性审查计 **6 条**：P1–P4 为 RPM 宏兼容性问题，P5 为 glibc 参数过滤损坏，P6 为 LLVM 默认配置缺少链接器/目标能力判断。严格按“未条件化的 clang/lld 链接选项”口径，P6 为 1 条；其余 5 条为一并发现的可移植性问题。完整逐提交覆盖见第 5 节。

证据约定：本文路径均相对工作目录；冒号后为原始文件行号。evidence 文件在每条原文前加原始行号，未改写错误文本。敏感字段已用 <REDACTED> 清除，full-log 保留原行序；页面去除登录表单/账户导航。来源 URL、UTC 获取时间、HTTP 状态和落盘 SHA256 见 raw/fetch_manifest.jsonl。所有源码 URL 均带固定 id，未用当前分支代替。

## 1. 构建概况、输入与实际状态

| 项目 | 取值及证据 |
|---|---|
| QB | [1224986](https://quickbuild.tizen.org/build/1224986/gbs_reports)，root/CI_TIZEN/TIZEN/Tizen/Tizen-Base-Dev/RBS/TRIGGER；raw/build_overview.html:4 |
| 项目/模式 | Tizen-Base-Dev；Full；Build Reference=Live。raw/full-log.txt:1695–1697；raw/build_overview.html:729,733 |
| 开始 | 2026-11-10 10:08:49（QB 页面未标时区）；raw/build_overview.html:824 |
| 结束/状态 | Failed；页面耗时 10 hours 38 minutes 33 seconds，由开始时间相加为 2026-11-10 20:47:22；页面未给独立结束时间字段。主日志最后失败标记 20:47:21,833。raw/build_overview.html:822,826；raw/full-log.txt:2656。此处不擅自把页面时间标成 UTC |
| 本轮输出快照 | tizen-base-dev_20261110.100848；raw/build.xml:3 |
| Base 输入 | reference 别名；raw/build.xml:4；raw/full-log.txt:1706 |
| Base 别名当前解析 | tizen-base-dev_20261030.061217；raw/reference/build.xml:3。仅证明采集时指向，不能倒推 11 月 10 日运行时别名不可变 |
| Unified 输入 | 本次为 Base 项目，unified_path_url 为空；raw/full-log.txt:1708 |
| 执行方式 | use_ngbs=yes；raw/full-log.txt:2316 |

Base 仓库原文（raw/full-log.txt:1706）：

    standard http://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/reference/repos/standard

TARGET_SNAPSHOT_URL（raw/full-log.txt:1501、1698；下载时使用同路径 HTTPS）：

    http://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848

### 1.1 本次人工提交清单

BUILD_PKG_LIST_ADD 为空，BUILD_PKG_LIST_MODIFY 为以下 11 行，BUILD_PKG_LIST_RM 为空（raw/full-log.txt:352–376；user_input_pkg_list 交叉核对在 1717）。完整 project、SHA、来源变量另见 [packages.tsv](packages.tsv)。下列原文不省略 SHA：

platform/upstream/elfutils@e85c8732d629af7ba3af70405866be2cd95781fe

platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede

platform/upstream/glibc@8c0ef595483cff83740db5136c51f74d32ed3edb

platform/upstream/keyutils@9369e0f2ee5212855f35e840a8561ff705f78536

platform/upstream/libtirpc@05ba2378f56fe0e594ad7a6b3679926dc0b7219e

platform/upstream/llvm@ae582c43c3c56e0c6330ee9f687ad687a1d50e3a

platform/upstream/ncurses@ca84f886ab3ff16950df206d04bf1fcb5d35572e

platform/upstream/pam@d3657c622b1b4f67629364097fe6d92b9718ec2f

platform/upstream/qemu-accel@d56ccabe60908ff85ccc65d7bad3d19022b8d301

platform/upstream/tiff@100eb75c202b68701542f84a05fbaef69f232a06

platform/upstream/zlib@05c0226e24f3ba8e8a577a4398bf2428138e8d6d

上述 11 行来自 full-log:362–372，全部来源变量为 BUILD_PKG_LIST_MODIFY。full-log:100–350 另有 251 个已合并后的 BUILD_PKG_LIST 项目（解析保存在 raw/effective_packages.json），它已经包含这 11 个替换 revision，不能把它当作“未含我们提交”的基线。251 个源码项目会展开为多个 spec/package，并不等于报表包名数。

输入 revision 以 full-log 的 BUILD_PKG_LIST_MODIFY、已合并 BUILD_PKG_LIST 和 export_src_git_commit_id_path 按导出包名精确匹配；8 个失败包分别映射到 gcc、glibc、pam、tiff 4 个源码项目。注意 raw/manifest.xml 未列出这 4 个失败项目，不能用产出 manifest 冒充它们的输入证据。交叉 GCC 包名不等于执行架构，不能把 gcc-riscv64 包失败写成 riscv64 架构失败。

### 1.2 QB 表格与日志目录双重核对

| 执行架构 | QB 成功 | succeeded/ 实际日志数 | QB 失败 | failed/ 实际日志数 | 依赖无法解析 | excluded | blocked |
|---|---:|---:|---:|---:|---:|---:|---:|
| armv7l | 251 | 251 | 7 | 7 | 0 | 6 | 0 |
| aarch64 | 251 | 251 | 7 | 7 | 0 | 6 | 0 |
| x86_64 | 255 | 255 | 8 | 8 | 0 | 1 | 0 |
| 合计 | 757 | 757 | 22 | 22 | 0 | 13 | 0 |

证据：QB 摘要 raw/report_combined.html:12–35；逐包完整矩阵同文件:48–1631。每架构 failed/ 和 succeeded/ 原始目录分别在 raw/directories/<架构>_failed.html、<架构>_succeeded.html，记录从第 4 行起；计数及集合校验见 raw/verification.txt:2–4。URL 解码后包名集合逐项一致（例如 libsigc%2B%2B 对应 libsigc++），不是只比较总数。报表 264 个包名 × 3 架构=792 个单元，757+22+13=792；没有 Expansion error/unresolvable/blocked 单元。依赖无法解析和 blocked 的 0 是完整状态矩阵的计数，不是从 failed/ 数推断。

实际架构目录仅 aarch64、armv7l、x86_64（raw/directories/architectures.html:5–7）。build.xml:8–12 虽列出 riscv64/ia32，但没有相应本轮日志目录；两者执行结果“未获取/未见执行记录”，不添入成功或失败统计。excluded 也不等于依赖无法解析。

## 2. 真正失败包：逐架构证据、提交关系与参照

### 2.1 参照取得情况与归因边界

已固定下载官方快照 `tizen-base-dev_20261103.083743`（raw/official/build.xml:3）。它与本轮 build.xml:4 都声明 Base=reference，且 raw/official/manifest.xml 中 11 个项目均不是本轮提交 SHA。但是，这只能构成“相同 Base 别名的官方参照”，不能视为严格同环境 A/B。

具体反证：本轮 raw/logs/x86_64/gcc.log:139,152 安装 binutils-2.43-1.6、rpm-4.14.1.1-1.4；参照 raw/official/logs/x86_64/gcc.log:139,152 为 binutils-2.43-1.21、rpm-4.14.1.1-2.4。交叉 GCC 的参照日志结束时间实际在 9 月 30 日，tiff 在 9 月 12 日，属官方快照沿用旧日志，不能谎称是 11 月 3 日用同一 Base 新编成功。pam 参照为 1.7.2，本次源码 spec 为 1.1.6（raw/official/logs/x86_64/pam.log:1323；raw/sources/pam/packaging/pam.spec:13），也不是只差一个补丁的比较。

**严格同一不可变 Base、去掉本轮提交后重编的参照：未获取。** 原因是 QB 保存的是 reference 别名，目录未提供对应历史 buildconfig/宏表；已取得官方日志显示环境及时间不同。本文不以这些成功日志单独证明“我们引起”或“原本就失败”。pam/tiff 的归因来自日志错误位置与新增表达式的直接对应；GCC/glibc 只确认实际 RPM 递归，保留因果归因。

下面每项均提供真实失败日志 URL、完整局部原文文件、参照成功日志 URL 和成功结束行。官方成功判据为 succeeded/ 成员 + Wrote: 产物 + finished 标记；仅文件名或 HTTP 200 不够。官方 manifest revision 只代表快照选择的源码，不额外声称继承日志一定使用该 revision。

### 2.2 总览

| 包名 | 失败执行架构 | 阶段 | 确定错误 | 归因 |
|---|---|---|---|---|
| gcc | armv7l, aarch64, x86_64 | configure 前的 RPM spec/宏展开 | RPM 宏递归，随后 %build shell EOF | 无法判断 |
| gcc-aarch64 | armv7l, x86_64 | configure 前的 RPM spec/宏展开 | RPM 宏递归，随后 %build shell EOF | 无法判断 |
| gcc-armv7hl | armv7l, aarch64, x86_64 | configure 前的 RPM spec/宏展开 | RPM 宏递归，随后 %build shell EOF | 无法判断 |
| gcc-armv7l | aarch64, x86_64 | configure 前的 RPM spec/宏展开 | RPM 宏递归，随后 %build shell EOF | 无法判断 |
| gcc-riscv64 | armv7l, aarch64, x86_64 | configure 前的 RPM spec/宏展开 | RPM 宏递归，随后 %build shell EOF | 无法判断 |
| glibc | armv7l, aarch64, x86_64 | configure 前的 RPM spec/宏展开 | RPM 宏递归，随后 %build shell EOF | 无法判断 |
| pam | armv7l, aarch64, x86_64 | configure 前的 RPM spec/宏展开 | 新增 %if 表达式无法解析 | 我们引起 |
| tiff | armv7l, aarch64, x86_64 | configure 前的 RPM spec/宏展开 | 新增 %if 表达式无法解析 | 我们引起 |

用户给定阶段中的 configure/编译/链接等尚未实际开始；这里保留“configure 前 RPM spec/宏展开”这一准确阶段。GCC/glibc 已完成依赖安装和 %prep，错误发生在生成/启动 %build 时；pam/tiff 在 rpmbuild 读 spec 时失败。GCC %prep 中 autoreconf 的 AC_ERROR 展开栈/obsolete 警告不是本轮第一个致命错误。

### 2.3.1 gcc / armv7l

本轮完整日志：[gcc.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/armv7l/failed/gcc.buildlog.txt)；本地 `raw/logs/armv7l/gcc.log:465`。错误前后最多各 40 行原文：[evidence/gcc_armv7l.txt](evidence/gcc_armv7l.txt)，范围 425–482。错误后不足 40 行因原日志已结束，未补造上下文。

[  180s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`（raw/full-log.txt:363；full-log 的 export_src_git_commit_id_path:2152）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[gcc / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/armv7l/succeeded/gcc.buildlog.txt)；本地 `raw/official/logs/armv7l/gcc.log:28614、28659`：

[ 2558s] 2ec147830ce2 finished "build gcc.spec" at Tue Nov  3 12:04:43 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.2 gcc-aarch64 / armv7l

本轮完整日志：[gcc-aarch64.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/armv7l/failed/gcc-aarch64.buildlog.txt)；本地 `raw/logs/armv7l/gcc-aarch64.log:471`。错误前后最多各 40 行原文：[evidence/gcc-aarch64_armv7l.txt](evidence/gcc-aarch64_armv7l.txt)，范围 431–488。错误后不足 40 行因原日志已结束，未补造上下文。

[  228s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`（raw/full-log.txt:363；full-log 的 export_src_git_commit_id_path:2080）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[gcc-aarch64 / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/armv7l/succeeded/gcc-aarch64.buildlog.txt)；本地 `raw/official/logs/armv7l/gcc-aarch64.log:12001、12155`：

[  936s] 4919c19d9f20 finished "build gcc-aarch64.spec" at Wed Sep 30 07:34:20 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.3 gcc-armv7hl / armv7l

本轮完整日志：[gcc-armv7hl.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/armv7l/failed/gcc-armv7hl.buildlog.txt)；本地 `raw/logs/armv7l/gcc-armv7hl.log:471`。错误前后最多各 40 行原文：[evidence/gcc-armv7hl_armv7l.txt](evidence/gcc-armv7hl_armv7l.txt)，范围 431–488。错误后不足 40 行因原日志已结束，未补造上下文。

[  230s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`（raw/full-log.txt:363；full-log 的 export_src_git_commit_id_path:2191）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[gcc-armv7hl / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/armv7l/succeeded/gcc-armv7hl.buildlog.txt)；本地 `raw/official/logs/armv7l/gcc-armv7hl.log:11988、12142`：

[  890s] 4919c19d9f20 finished "build gcc-armv7hl.spec" at Wed Sep 30 07:33:33 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.4 gcc-riscv64 / armv7l

本轮完整日志：[gcc-riscv64.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/armv7l/failed/gcc-riscv64.buildlog.txt)；本地 `raw/logs/armv7l/gcc-riscv64.log:471`。错误前后最多各 40 行原文：[evidence/gcc-riscv64_armv7l.txt](evidence/gcc-riscv64_armv7l.txt)，范围 431–488。错误后不足 40 行因原日志已结束，未补造上下文。

[  228s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`（raw/full-log.txt:363；full-log 的 export_src_git_commit_id_path:2230）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[gcc-riscv64 / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/armv7l/succeeded/gcc-riscv64.buildlog.txt)；本地 `raw/official/logs/armv7l/gcc-riscv64.log:11979、12133`：

[ 1149s] 4919c19d9f20 finished "build gcc-riscv64.spec" at Wed Sep 30 07:37:08 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.5 glibc / armv7l

本轮完整日志：[glibc.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/armv7l/failed/glibc.buildlog.txt)；本地 `raw/logs/armv7l/glibc.log:416`。错误前后最多各 40 行原文：[evidence/glibc_armv7l.txt](evidence/glibc_armv7l.txt)，范围 376–433。错误后不足 40 行因原日志已结束，未补造上下文。

[   44s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/glibc@8c0ef595483cff83740db5136c51f74d32ed3edb`（raw/full-log.txt:364；full-log 的 export_src_git_commit_id_path:2040）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[glibc / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/armv7l/succeeded/glibc.buildlog.txt)；本地 `raw/official/logs/armv7l/glibc.log:27276、27302`：

[  676s] 2ec147830ce2 finished "build glibc.spec" at Tue Nov  3 10:55:42 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.6 pam / armv7l

本轮完整日志：[pam.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/armv7l/failed/pam.buildlog.txt)；本地 `raw/logs/armv7l/pam.log:308`。错误前后最多各 40 行原文：[evidence/pam_armv7l.txt](evidence/pam_armv7l.txt)，范围 268–314。错误后不足 40 行因原日志已结束，未补造上下文。

[   40s] error: parse error in expression

阶段：RPM spec 条件解析，尚未 configure。构建日志下一行给出 bad %if condition；对应 `raw/sources/pam/packaging/pam.spec:85` 的新增 `%if %{toolchain_is clang}`。pam 日志的生成 spec:117 对应仓库 pam.spec:85，不能混用行号。

判定：**我们引起**，仅指本次新增表达式造成这个解析阻断；并非已验证移除该表达式后整包通过。宏未定义时原样残留的机制见 raw/macro_probes.txt:33–39；本轮实际宏定义来自何处、是否缺失或返回非数值未获取，因此不把该细节当作已运行验证的事实。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/pam@d3657c622b1b4f67629364097fe6d92b9718ec2f`（raw/full-log.txt:369；full-log 的 export_src_git_commit_id_path:2115）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[pam / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/armv7l/succeeded/pam.buildlog.txt)；本地 `raw/official/logs/armv7l/pam.log:1333、1355`：

[  119s] 2ec147830ce2 finished "build pam.spec" at Tue Nov  3 10:38:05 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 pam/tiff 探测修复。

### 2.3.7 tiff / armv7l

本轮完整日志：[tiff.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/armv7l/failed/tiff.buildlog.txt)；本地 `raw/logs/armv7l/tiff.log:304`。错误前后最多各 40 行原文：[evidence/tiff_armv7l.txt](evidence/tiff_armv7l.txt)，范围 264–310。错误后不足 40 行因原日志已结束，未补造上下文。

[   53s] error: parse error in expression

阶段：RPM spec 条件解析，尚未 configure。日志下一行给出生成 tiff.spec:3 的 bad %if condition；对应仓库 `raw/sources/tiff/packaging/tiff.spec:2` 新增 `%if %{toolchain_is clang}`。

判定：**我们引起**，仅指本次新增表达式造成这个解析阻断；并非已验证移除该表达式后整包通过。宏未定义时原样残留的机制见 raw/macro_probes.txt:33–39；本轮实际宏定义来自何处、是否缺失或返回非数值未获取，因此不把该细节当作已运行验证的事实。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/tiff@100eb75c202b68701542f84a05fbaef69f232a06`（raw/full-log.txt:371；full-log 的 export_src_git_commit_id_path:2204）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[tiff / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/armv7l/succeeded/tiff.buildlog.txt)；本地 `raw/official/logs/armv7l/tiff.log:823、841`：

[  109s] 632e5366db7a finished "build tiff.spec" at Sat Sep 12 19:33:15 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 pam/tiff 探测修复。

### 2.3.8 gcc / aarch64

本轮完整日志：[gcc.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/aarch64/failed/gcc.buildlog.txt)；本地 `raw/logs/aarch64/gcc.log:467`。错误前后最多各 40 行原文：[evidence/gcc_aarch64.txt](evidence/gcc_aarch64.txt)，范围 427–484。错误后不足 40 行因原日志已结束，未补造上下文。

[  181s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`（raw/full-log.txt:363；full-log 的 export_src_git_commit_id_path:2152）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[gcc / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/aarch64/succeeded/gcc.buildlog.txt)；本地 `raw/official/logs/aarch64/gcc.log:26824、26873`：

[ 2044s] 2ec147830ce2 finished "build gcc.spec" at Tue Nov  3 12:28:00 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.9 gcc-armv7hl / aarch64

本轮完整日志：[gcc-armv7hl.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/aarch64/failed/gcc-armv7hl.buildlog.txt)；本地 `raw/logs/aarch64/gcc-armv7hl.log:473`。错误前后最多各 40 行原文：[evidence/gcc-armv7hl_aarch64.txt](evidence/gcc-armv7hl_aarch64.txt)，范围 433–490。错误后不足 40 行因原日志已结束，未补造上下文。

[  233s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`（raw/full-log.txt:363；full-log 的 export_src_git_commit_id_path:2191）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[gcc-armv7hl / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/aarch64/succeeded/gcc-armv7hl.buildlog.txt)；本地 `raw/official/logs/aarch64/gcc-armv7hl.log:11118、11272`：

[  838s] 4919c19d9f20 finished "build gcc-armv7hl.spec" at Wed Sep 30 08:11:25 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.10 gcc-armv7l / aarch64

本轮完整日志：[gcc-armv7l.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/aarch64/failed/gcc-armv7l.buildlog.txt)；本地 `raw/logs/aarch64/gcc-armv7l.log:473`。错误前后最多各 40 行原文：[evidence/gcc-armv7l_aarch64.txt](evidence/gcc-armv7l_aarch64.txt)，范围 433–490。错误后不足 40 行因原日志已结束，未补造上下文。

[  235s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`（raw/full-log.txt:363；full-log 的 export_src_git_commit_id_path:2113）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[gcc-armv7l / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/aarch64/succeeded/gcc-armv7l.buildlog.txt)；本地 `raw/official/logs/aarch64/gcc-armv7l.log:11119、11273`：

[  837s] 4919c19d9f20 finished "build gcc-armv7l.spec" at Wed Sep 30 08:11:25 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.11 gcc-riscv64 / aarch64

本轮完整日志：[gcc-riscv64.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/aarch64/failed/gcc-riscv64.buildlog.txt)；本地 `raw/logs/aarch64/gcc-riscv64.log:473`。错误前后最多各 40 行原文：[evidence/gcc-riscv64_aarch64.txt](evidence/gcc-riscv64_aarch64.txt)，范围 433–490。错误后不足 40 行因原日志已结束，未补造上下文。

[  235s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`（raw/full-log.txt:363；full-log 的 export_src_git_commit_id_path:2230）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[gcc-riscv64 / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/aarch64/succeeded/gcc-riscv64.buildlog.txt)；本地 `raw/official/logs/aarch64/gcc-riscv64.log:11108、11262`：

[ 1043s] 4919c19d9f20 finished "build gcc-riscv64.spec" at Wed Sep 30 08:14:56 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.12 glibc / aarch64

本轮完整日志：[glibc.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/aarch64/failed/glibc.buildlog.txt)；本地 `raw/logs/aarch64/glibc.log:418`。错误前后最多各 40 行原文：[evidence/glibc_aarch64.txt](evidence/glibc_aarch64.txt)，范围 378–435。错误后不足 40 行因原日志已结束，未补造上下文。

[   48s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/glibc@8c0ef595483cff83740db5136c51f74d32ed3edb`（raw/full-log.txt:364；full-log 的 export_src_git_commit_id_path:2040）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[glibc / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/aarch64/succeeded/glibc.buildlog.txt)；本地 `raw/official/logs/aarch64/glibc.log:28810、28836`：

[  866s] 2ec147830ce2 finished "build glibc.spec" at Tue Nov  3 11:18:02 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.13 pam / aarch64

本轮完整日志：[pam.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/aarch64/failed/pam.buildlog.txt)；本地 `raw/logs/aarch64/pam.log:310`。错误前后最多各 40 行原文：[evidence/pam_aarch64.txt](evidence/pam_aarch64.txt)，范围 270–316。错误后不足 40 行因原日志已结束，未补造上下文。

[   42s] error: parse error in expression

阶段：RPM spec 条件解析，尚未 configure。构建日志下一行给出 bad %if condition；对应 `raw/sources/pam/packaging/pam.spec:85` 的新增 `%if %{toolchain_is clang}`。pam 日志的生成 spec:117 对应仓库 pam.spec:85，不能混用行号。

判定：**我们引起**，仅指本次新增表达式造成这个解析阻断；并非已验证移除该表达式后整包通过。宏未定义时原样残留的机制见 raw/macro_probes.txt:33–39；本轮实际宏定义来自何处、是否缺失或返回非数值未获取，因此不把该细节当作已运行验证的事实。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/pam@d3657c622b1b4f67629364097fe6d92b9718ec2f`（raw/full-log.txt:369；full-log 的 export_src_git_commit_id_path:2115）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[pam / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/aarch64/succeeded/pam.buildlog.txt)；本地 `raw/official/logs/aarch64/pam.log:1336、1358`：

[  146s] 2ec147830ce2 finished "build pam.spec" at Tue Nov  3 10:55:13 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 pam/tiff 探测修复。

### 2.3.14 tiff / aarch64

本轮完整日志：[tiff.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/aarch64/failed/tiff.buildlog.txt)；本地 `raw/logs/aarch64/tiff.log:306`。错误前后最多各 40 行原文：[evidence/tiff_aarch64.txt](evidence/tiff_aarch64.txt)，范围 266–312。错误后不足 40 行因原日志已结束，未补造上下文。

[   57s] error: parse error in expression

阶段：RPM spec 条件解析，尚未 configure。日志下一行给出生成 tiff.spec:3 的 bad %if condition；对应仓库 `raw/sources/tiff/packaging/tiff.spec:2` 新增 `%if %{toolchain_is clang}`。

判定：**我们引起**，仅指本次新增表达式造成这个解析阻断；并非已验证移除该表达式后整包通过。宏未定义时原样残留的机制见 raw/macro_probes.txt:33–39；本轮实际宏定义来自何处、是否缺失或返回非数值未获取，因此不把该细节当作已运行验证的事实。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/tiff@100eb75c202b68701542f84a05fbaef69f232a06`（raw/full-log.txt:371；full-log 的 export_src_git_commit_id_path:2204）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[tiff / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/aarch64/succeeded/tiff.buildlog.txt)；本地 `raw/official/logs/aarch64/tiff.log:827、845`：

[  165s] 632e5366db7a finished "build tiff.spec" at Sat Sep 12 13:40:13 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 pam/tiff 探测修复。

### 2.3.15 gcc / x86_64

本轮完整日志：[gcc.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/x86_64/failed/gcc.buildlog.txt)；本地 `raw/logs/x86_64/gcc.log:448`。错误前后最多各 40 行原文：[evidence/gcc_x86_64.txt](evidence/gcc_x86_64.txt)，范围 408–465。错误后不足 40 行因原日志已结束，未补造上下文。

[   57s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`（raw/full-log.txt:363；full-log 的 export_src_git_commit_id_path:2152）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[gcc / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/x86_64/succeeded/gcc.buildlog.txt)；本地 `raw/official/logs/x86_64/gcc.log:26366、26417`：

[  917s] 2ec147830ce2 finished "build gcc.spec" at Tue Nov  3 11:20:44 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.16 gcc-aarch64 / x86_64

本轮完整日志：[gcc-aarch64.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/x86_64/failed/gcc-aarch64.buildlog.txt)；本地 `raw/logs/x86_64/gcc-aarch64.log:456`。错误前后最多各 40 行原文：[evidence/gcc-aarch64_x86_64.txt](evidence/gcc-aarch64_x86_64.txt)，范围 416–473。错误后不足 40 行因原日志已结束，未补造上下文。

[   98s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`（raw/full-log.txt:363；full-log 的 export_src_git_commit_id_path:2080）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[gcc-aarch64 / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/x86_64/succeeded/gcc-aarch64.buildlog.txt)；本地 `raw/official/logs/x86_64/gcc-aarch64.log:11086、11240`：

[ 1167s] 4919c19d9f20 finished "build gcc-aarch64.spec" at Wed Sep 30 06:56:47 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.17 gcc-armv7hl / x86_64

本轮完整日志：[gcc-armv7hl.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/x86_64/failed/gcc-armv7hl.buildlog.txt)；本地 `raw/logs/x86_64/gcc-armv7hl.log:456`。错误前后最多各 40 行原文：[evidence/gcc-armv7hl_x86_64.txt](evidence/gcc-armv7hl_x86_64.txt)，范围 416–473。错误后不足 40 行因原日志已结束，未补造上下文。

[  102s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`（raw/full-log.txt:363；full-log 的 export_src_git_commit_id_path:2191）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[gcc-armv7hl / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/x86_64/succeeded/gcc-armv7hl.buildlog.txt)；本地 `raw/official/logs/x86_64/gcc-armv7hl.log:11103、11257`：

[ 1048s] 4919c19d9f20 finished "build gcc-armv7hl.spec" at Wed Sep 30 07:02:51 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.18 gcc-armv7l / x86_64

本轮完整日志：[gcc-armv7l.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/x86_64/failed/gcc-armv7l.buildlog.txt)；本地 `raw/logs/x86_64/gcc-armv7l.log:456`。错误前后最多各 40 行原文：[evidence/gcc-armv7l_x86_64.txt](evidence/gcc-armv7l_x86_64.txt)，范围 416–473。错误后不足 40 行因原日志已结束，未补造上下文。

[  102s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`（raw/full-log.txt:363；full-log 的 export_src_git_commit_id_path:2113）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[gcc-armv7l / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/x86_64/succeeded/gcc-armv7l.buildlog.txt)；本地 `raw/official/logs/x86_64/gcc-armv7l.log:11103、11257`：

[ 1100s] 4919c19d9f20 finished "build gcc-armv7l.spec" at Wed Sep 30 06:55:36 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.19 gcc-riscv64 / x86_64

本轮完整日志：[gcc-riscv64.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/x86_64/failed/gcc-riscv64.buildlog.txt)；本地 `raw/logs/x86_64/gcc-riscv64.log:456`。错误前后最多各 40 行原文：[evidence/gcc-riscv64_x86_64.txt](evidence/gcc-riscv64_x86_64.txt)，范围 416–473。错误后不足 40 行因原日志已结束，未补造上下文。

[  102s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`（raw/full-log.txt:363；full-log 的 export_src_git_commit_id_path:2230）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[gcc-riscv64 / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/x86_64/succeeded/gcc-riscv64.buildlog.txt)；本地 `raw/official/logs/x86_64/gcc-riscv64.log:11099、11253`：

[ 1497s] 4919c19d9f20 finished "build gcc-riscv64.spec" at Wed Sep 30 07:01:31 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.20 glibc / x86_64

本轮完整日志：[glibc.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/x86_64/failed/glibc.buildlog.txt)；本地 `raw/logs/x86_64/glibc.log:401`。错误前后最多各 40 行原文：[evidence/glibc_x86_64.txt](evidence/glibc_x86_64.txt)，范围 361–418。错误后不足 40 行因原日志已结束，未补造上下文。

[   26s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

阶段：%prep 后的 RPM 宏展开/%build 脚本生成；第一错误是递归，后面的 shell 引号/花括号 EOF 为后续症状，不能按 C/C++ 链接错误分类。判定：**无法判断**是否由这次提交相对于严格同 Base 的原始状态引起。P1/P2 所示提交代码存在同名宏自引用缺陷，离线可复现相同诊断；本轮未取得完整宏展开链，不能将相似诊断当成同环境复现。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/glibc@8c0ef595483cff83740db5136c51f74d32ed3edb`（raw/full-log.txt:364；full-log 的 export_src_git_commit_id_path:2040）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[glibc / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/x86_64/succeeded/glibc.buildlog.txt)；本地 `raw/official/logs/x86_64/glibc.log:57686、57714`：

[  406s] 2ec147830ce2 finished "build glibc.spec" at Tue Nov  3 11:03:49 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 宏兼容方案；实施前需补本轮宏表确认。

### 2.3.21 pam / x86_64

本轮完整日志：[pam.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/x86_64/failed/pam.buildlog.txt)；本地 `raw/logs/x86_64/pam.log:295`。错误前后最多各 40 行原文：[evidence/pam_x86_64.txt](evidence/pam_x86_64.txt)，范围 255–299。错误后不足 40 行因原日志已结束，未补造上下文。

[   24s] error: parse error in expression

阶段：RPM spec 条件解析，尚未 configure。构建日志下一行给出 bad %if condition；对应 `raw/sources/pam/packaging/pam.spec:85` 的新增 `%if %{toolchain_is clang}`。pam 日志的生成 spec:117 对应仓库 pam.spec:85，不能混用行号。

判定：**我们引起**，仅指本次新增表达式造成这个解析阻断；并非已验证移除该表达式后整包通过。宏未定义时原样残留的机制见 raw/macro_probes.txt:33–39；本轮实际宏定义来自何处、是否缺失或返回非数值未获取，因此不把该细节当作已运行验证的事实。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/pam@d3657c622b1b4f67629364097fe6d92b9718ec2f`（raw/full-log.txt:369；full-log 的 export_src_git_commit_id_path:2115）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[pam / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/x86_64/succeeded/pam.buildlog.txt)；本地 `raw/official/logs/x86_64/pam.log:1318、1340`：

[   43s] 2ec147830ce2 finished "build pam.spec" at Tue Nov  3 10:52:24 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 pam/tiff 探测修复。

### 2.3.22 tiff / x86_64

本轮完整日志：[tiff.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261110.100848/builddata/buildlogs/standard/x86_64/failed/tiff.buildlog.txt)；本地 `raw/logs/x86_64/tiff.log:291`。错误前后最多各 40 行原文：[evidence/tiff_x86_64.txt](evidence/tiff_x86_64.txt)，范围 251–295。错误后不足 40 行因原日志已结束，未补造上下文。

[   31s] error: parse error in expression

阶段：RPM spec 条件解析，尚未 configure。日志下一行给出生成 tiff.spec:3 的 bad %if condition；对应仓库 `raw/sources/tiff/packaging/tiff.spec:2` 新增 `%if %{toolchain_is clang}`。

判定：**我们引起**，仅指本次新增表达式造成这个解析阻断；并非已验证移除该表达式后整包通过。宏未定义时原样残留的机制见 raw/macro_probes.txt:33–39；本轮实际宏定义来自何处、是否缺失或返回非数值未获取，因此不把该细节当作已运行验证的事实。

与提交清单关系：**本包源码就在列表中**，`platform/upstream/tiff@100eb75c202b68701542f84a05fbaef69f232a06`（raw/full-log.txt:371；full-log 的 export_src_git_commit_id_path:2204）。因此无需依靠猜测某个间接依赖来建立提交关系。

官方成功参照：[tiff / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261103.083743/builddata/buildlogs/standard/x86_64/succeeded/tiff.buildlog.txt)；本地 `raw/official/logs/x86_64/tiff.log:809、827`：

[   69s] 632e5366db7a finished "build tiff.spec" at Sat Sep 12 12:15:42 UTC 2026.

参照结论：官方快照中该包有成功产物，但严格同 Base 参照仍未获取，限制见 2.1。修复建议见第 4 节 pam/tiff 探测修复。

## 3. 依赖无法解析与连锁根源

本轮完整报表中依赖无法解析为 **0**（三个架构均 0），根源分组数量 0、包名列表为空；没有可据证据列出的“某失败包缺产物导致 unresolvable”链。来源为第 1.2 节逐单元计数及 raw/verification.txt:2–4。

5 个 GCC 包各自有独立 failed/ 日志及宏递归错误，不能将 gcc-aarch64 等直接归为 gcc 主包失败的依赖连带。也不能从“没有 unresolved”推出新 gcc/glibc 产物被全部下游成功使用：例如当前 gcc 构建安装的 gcc 仍为 14.2.0-1.23（raw/logs/x86_64/gcc.log:142,247），失败目录反映的是本轮目标构建结果。

## 4. 候选修复：保持三种组合兼容

所有方案只写在本文；未修改 spec/源码、未提交 Gerrit、未触发 QB。下面的“预期”是方案设计，不是已完成三种组合构建或行为验证。这里同时给出归因已确定的 pam/tiff 和仍待闭环的 GCC/glibc 修复建议，避免只修最先暴露的一层。

### 4.1 pam：去掉对项目专属宏的硬依赖，修复版本脚本探测（推荐）

对应提交 `platform/upstream/pam@d3657c622b1b4f67629364097fe6d92b9718ec2f`；新增行见 raw/commits/pam/tip.patch:29–31，固定源码 packaging/pam.spec:85–87：

    85: %if %{toolchain_is clang}
    86: export LDFLAGS="%{?build_ldflags} -Wl,--undefined-version"
    87: %endif

为什么 GCC Base 失败：rpmbuild 在任何编译器启动之前先求值 %if；此表达式在本轮无法变为合法条件，日志明确报 bad %if。条件名检查的是项目工具链宏，不能代表实际链接器；LLVM+GNU ld 也是 clang。不能以“GNU ld 不支持 --undefined-version”解释本轮错误。

推荐：在包自己的 configure.in:179–213 修正探测对象和版本脚本的一致性，再删除 spec 中新增的条件/全局宽松选项。现有汇编对象使用 `.symver _sym,sym@VERS`（configure.in:183–184），map 却只有 VERS_1、VERS_2（:186–194），版本名不一致，不能把这个测试失败视为链接器不支持 version-script。

候选具体改法：保留独立的 .symver 能力测试；将 --version-script 探测改为两个实际定义的 C 符号 probe_v1、probe_v2（或让汇编版本与 map 精确匹配），map 分别导出到 VERS_1、VERS_2，并设 local:*；用当前 $CC/$CFLAGS/$LDFLAGS 做 -fPIC/-shared 链接，维持原来的 HAVE_VERSIONING 分支及真正的 libpam.map。探测代码而非业务导出引入这两个名字；清理 conftest，不把探测符号编入 libpam。包内注释说明“探测脚本只引用对象实际定义且版本一致的符号，使 GNU ld/lld 得到同一结果”。

三组合预期：GCC+GNU ld、LLVM+GNU ld、LLVM+lld 都对同一有效版本脚本返回成功，无需凭编译器名称猜链接器。副作用：修改 configure 缓存测试，需要重新生成 configure；如果还有真正的导出表拼写问题，lld 会继续报出，应逐条修正，不能再次全局放宽。需验证 raw/sources/pam/libpam/libpam.map 所有 LIBPAM 版本节点、rpm provides、导出集合/可见性，以及链接旧版消费者并运行基础 PAM 测试。

短期备选：在原 %if 外加“toolchain_is 宏存在”的独立条件 `%if 0%{?toolchain_is:1}`，仅内层调用原宏，保留原名字/用法；若要决定是否附加链接选项，应针对 $CC 实际选中的链接器进行能力探测。不要只在表达式前拼一个 0 却仍展开不存在的函数宏。此备选只消除缺宏解析问题，保留对未定义版本符号的宽松政策，不能视为 ABI 根因修复；不推荐作为最终方案。

### 4.2 tiff：同时修 Autoconf/CMake 的空对象探测（推荐）

对应提交 `platform/upstream/tiff@100eb75c202b68701542f84a05fbaef69f232a06`；新增行 raw/commits/tiff/tip.patch:28–30；固定源码 packaging/tiff.spec:2–4：

    2: %if %{toolchain_is clang}
    3: %global build_ldflags %{build_ldflags} -Wl,--undefined-version
    4: %endif

当前直接失败同样是新 %if 的 RPM 解析错误。即使外层宏可用，第 3 行还假设 build_ldflags 已定义，存在 P1 同类二次问题。

推荐删除这 3 行 workaround，在 configure.ac:132–142 和 cmake/LinkerChecks.cmake:33–43 同步修复探测。当前 map 两个节点都写 global:sym，而测试 C 程序不定义 sym：

    132:   cat > conftest.map <<EOF
    133: VERS_1 {
    134:         global: sym;
    135: };
    136: 
    137: VERS_2 {
    138:         global: sym;
    139: } VERS_1;
    140: EOF
    141:   AC_LINK_IFELSE([AC_LANG_PROGRAM([], [])],
    142:                  [have_ld_version_script=yes], [have_ld_version_script=no])

具体候选：map 使用 VERS_1 导出 probe_v1、VERS_2 导出 probe_v2 并继承 VERS_1；测试源实际定义两个函数，再定义 main。Autoconf 用 AC_LANG_PROGRAM 的声明/定义参数放函数；CMake check_c_source_compiles 使用相同源串。继续保存/恢复 LDFLAGS/CMAKE_REQUIRED_FLAGS。真实 libtiff/libtiffxx 版本脚本不改为宽松模式，local:* 语义保留。

三组合预期：三个组合都能解析 spec，对有效 probe 返回支持，并在正式链接保留版本脚本；没有 lld 专属 flag。副作用：Autoconf、CMake 两套测试均需更新，旧 configure cache 需清掉；这不是禁用 ABI 检查。测试至少比较 LIBTIFF/LIBTIFFXX 版本节点、隐藏符号、rpm provides、使用旧版本节点的消费者，并运行包原有测试。仅通过编译不足以证明“行为不变”。

备选是先做 toolchain_is 存在性守卫，并在读取 flags 时用 `%{?build_ldflags}`；可快速解除解析阻断，但保留全包 --undefined-version 的副作用，且无法修正探测本身，因此不推荐。

### 4.3 GCC 五个 spec：先守住宏存在性（归因待补证，缺陷可复现）

对应提交 `platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`，5 个新增相同行见 raw/commits/gcc/tip.patch:25,37,49,61,73。gcc.spec:31，另外四个 cross spec:34：

    30: %define _toolchain_override gcc
    31: %global build_ldflags %(echo "%{build_ldflags}" | sed "s/-fuse-ld=lld[[:space:]]*//")

推荐仅在 build_ldflags 原本存在时重定义，过滤准确的 -fuse-ld=lld 参数，并保留其他参数和未定义状态；候选结构：

    %if 0%{?build_ldflags:1}
    %global build_ldflags %(echo "%{build_ldflags}" | sed "s/-fuse-ld=lld[[:space:]]*//")
    %endif

这是最小兼容修复骨架，保留原函数/宏含义。进一步应把原字符串过滤改为匹配完整参数（避免误删有前后缀的字符串）；不要因为仅验证一个空输入就声称所有 flags 引号都安全。

区别依据是“宏是否存在”，不是 GCC/Clang 名字。GCC Base 缺宏时原样跳过，不定义自递归宏；LLVM+GNU ld 的其他 flags 保留；LLVM+lld 项目中仅本 GCC 包依原有 _toolchain_override gcc 使用 GCC，并去掉选中 lld 的参数，保持原有 bootstrap 策略。这不等于证明 GCC 源码本身可直接用 Clang/lld 构建；若要求连此包也必须实际使用三种编译器/链接器，需要单独改变既有策略并验证，本文不承诺。

备选把 RHS 改为 %{?build_ldflags} 能避免缺宏递归，但会把“未定义”改成“已定义为空”，可能影响后续存在性判断，所以推荐外层存在性守卫。验证：本轮 RPM 4.14 宏环境的 rpmspec 展开；缺宏、空值、有/无 -fuse-ld=lld、有 -fuse-ld=bfd、多参数/引号；五个 spec 与三种项目配置都要覆盖。当前仅在本机 RPM 4.18.2 做只读字符串展开实验（raw/macro_probes.txt:5–50），未执行构建。

### 4.4 glibc：宏守卫 + 完整参数过滤（归因待补证）

对应 `platform/upstream/glibc@8c0ef595483cff83740db5136c51f74d32ed3edb`。tip.patch:30 显示父提交已经有同名宏不安全自引用；本 tip 在 :34 扩展了过滤条件。因此，不能说“本 tip 新增的 --gc-sections sed 导致了本次宏递归”。相对官方快照的累计差异 raw/commits/glibc/submitted_vs_official.diff:32 则确实包含这一宏赋值。

推荐按 GCC 方案保留缺宏状态，同时按完整参数处理 -fuse-ld=lld 和 -Wl 的逗号子项：删除整个独立 -fuse-ld=lld；对 -Wl,... 只删除 --gc-sections 子项，若剩余子项为空则丢弃整个 -Wl 参数，否则重组前缀及剩余项。保留 -z,relro、--as-needed 等其他项；支持单独 -Wl,--gc-sections 和合并写法。不要仅交换两个 sed 的顺序，因合并前缀还有另一类损坏风险。

三项目配置预期：GCC Base 缺宏不创建自引用；LLVM+GNU ld 不污染其余 flags；LLVM+lld 项目中保留原有 _toolchain_override gcc（glibc.spec:36），glibc 自身仍按原策略走 GCC/GNU ld，并移除它的部分链接不适用的 --gc-sections。副作用是本包停用该优化可能增加体积，须以 ABI/运行测试评估；不得改变其他包工具链。

验证夹具：未定义、空、单独 -Wl,--gc-sections、-Wl,-z,relro,--gc-sections、-Wl,--gc-sections,-z,relro、重复选项及 -fuse-ld=bfd；断言不产出裸 -Wl，不丢失其他参数。随后检查 glibc 的 -r 链接和共享库导出/启动器行为。P5 本地文本探针证据见下节；本任务没有启动 glibc 构建。

## 5. 对全部 11 个提交的预防性 diff 审查

审查单位为第 1.1 节每个固定 SHA 的 tip 相对父提交差异；11 份完整 patch 保存于 raw/commits/<项目末段>/tip.patch。另保存 submitted_vs_official.diff 辅助辨别旧改动，不能把累计差异全部归给 tip（pam 累计差异尤其大且版本不同）。成功/未执行的 spec 也照样审查；“未发现”仅限本项编译器/链接器兼容性检查，不代表运行行为或 ABI 已证明等价。

| project@sha | 本轮执行状态及证据 | diff 检查结论 |
|---|---|---|
| `platform/upstream/elfutils@e85c8732d629af7ba3af70405866be2cd95781fe` | 3 架构成功；raw/report_combined.html:342 | 未发现未条件化的 clang/lld 专属选项；仅删 elf_scncnt 版本表项。tip.patch:17–24。 |
| `platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede` | 主包/4 个 cross spec 有失败；gcc-contrib 成功；native 对应 cross spec excluded；raw/report_combined.html:402,408,414,420,426,432 | P1：5 个 spec 对 build_ldflags 存在性的假设。 |
| `platform/upstream/glibc@8c0ef595483cff83740db5136c51f74d32ed3edb` | 3 架构失败；raw/report_combined.html:462 | P2（继承的宏问题）+P5（tip 新增的参数过滤问题）。 |
| `platform/upstream/keyutils@9369e0f2ee5212855f35e840a8561ff705f78536` | 3 架构成功；raw/report_combined.html:582 | 未发现；删 keyctl_restrict / keyctl_dh_compute_kdf_alloc 表项。tip.patch:27–36。 |
| `platform/upstream/libtirpc@05ba2378f56fe0e594ad7a6b3679926dc0b7219e` | 3 架构成功；raw/report_combined.html:738 | 未发现；删版本表中的若干名字，没有新增编译器/链接器专属开关。tip.patch:27–80。 |
| `platform/upstream/llvm@ae582c43c3c56e0c6330ee9f687ad687a1d50e3a` | 3 架构成功；raw/report_combined.html:804 | P6：clang.cfg 无链接器/目标守卫的 pack-relative-relocs；--as-needed 行为风险另列观察。 |
| `platform/upstream/ncurses@ca84f886ab3ff16950df206d04bf1fcb5d35572e` | 3 架构成功；raw/report_combined.html:852 | 未发现；安装后清理导出给消费者的 -fuse-ld=lld，是减少依赖。tip.patch:18–25。 |
| `platform/upstream/pam@d3657c622b1b4f67629364097fe6d92b9718ec2f` | 3 架构失败；raw/report_combined.html:912 | P3：新增 %if 对 toolchain_is 的硬依赖；GNU ld 也支持 --undefined-version。 |
| `platform/upstream/qemu-accel@d56ccabe60908ff85ccc65d7bad3d19022b8d301` | 3 个 spec：x86_64 成功；armv7l/aarch64 excluded；raw/report_combined.html:1386,1392,1398 | 未发现；3 个 spec 从加速工具列表移除 tar，不是专属链接选项。tip.patch:29–60。 |
| `platform/upstream/tiff@100eb75c202b68701542f84a05fbaef69f232a06` | 3 架构失败；raw/report_combined.html:1488 | P4：toolchain_is 硬依赖，并有 build_ldflags 自引用假设。 |
| `platform/upstream/zlib@05c0226e24f3ba8e8a577a4398bf2428138e8d6d` | 3 架构成功；raw/report_combined.html:1620 | 未发现 GNU ld 不支持的选项；将 LDFLAGS 传给探测并加入 --undefined-version，GNU ld 可接受。tip.patch:46,73。 |

### P1 — GCC 宏缺失时形成自引用（重要）

项目 `platform/upstream/gcc@fb1beac1e7fe0c8bc5436911b9601996ed1e1ede`；packaging/gcc.spec:31 及 gcc-aarch64/gcc-armv7hl/gcc-armv7l/gcc-riscv64.spec:34。原文：

    31: %global build_ldflags %(echo "%{build_ldflags}" | sed "s/-fuse-ld=lld[[:space:]]*//")

输入条件为旧 GCC 项目未定义 build_ldflags。未定义宏的字面文本被定义回同一个宏，后续展开递归；不应把“不含 -fuse-ld=lld”误当成“宏一定存在”。本机离线探针 raw/macro_probes.txt:14–21 可复现诊断，实际本轮日志见第 2 节。缺陷成立；是否就是本轮每条递归的完整展开根因尚未闭环。候选修复/三组合影响见 4.3。

### P2 — glibc 继承相同宏存在性假设（重要）

项目 `platform/upstream/glibc@8c0ef595483cff83740db5136c51f74d32ed3edb`；packaging/glibc.spec:40：

    40: %global build_ldflags %(echo "%{build_ldflags}" | sed -e "s/-fuse-ld=lld[[:space:]]*//" -e "s/,--gc-sections//g" -e "s/-Wl,--gc-sections[[:space:]]*//g")

同样在缺宏时自递归。父提交原文仍见 raw/commits/glibc/tip.patch:30，故标“提交源码中已有问题”，而非本 tip 新引入；影响三种项目宏配置，与真正使用 GCC 还是 Clang 并非等价条件。方案见 4.4。

### P3 — pam 用未保证可用的项目宏做 RPM 条件（重要）

项目 `platform/upstream/pam@d3657c622b1b4f67629364097fe6d92b9718ec2f`；packaging/pam.spec:85–87；原文见 4.1，diff 为 raw/commits/pam/tip.patch:29–31。本轮 generated spec:117 正落在该新条件上。后果为 GCC Base 在 rpmbuild 解析阶段退出；宏缺失的最小机制探针见 raw/macro_probes.txt:33–39。不能靠“Clang 才接受该参数”解释或修复。推荐修复探测本身，短期才用宏存在性守卫，见 4.1。

### P4 — tiff 的新条件和 flags 宏假设（重要）

项目 `platform/upstream/tiff@100eb75c202b68701542f84a05fbaef69f232a06`；packaging/tiff.spec:2–4；原文见 4.2，diff raw/commits/tiff/tip.patch:28–30。当前先触发 bad %if；在 toolchain_is 存在但 build_ldflags 缺失的另一环境，后续自引用也不安全。两层视为同一新增块的兼容问题，不重复凑数。推荐修复 Autoconf/CMake 探测，见 4.2。

### P5 — glibc 的 sed 顺序会生成裸 -Wl（重要，预防性）

同 `platform/upstream/glibc@8c0ef595483cff83740db5136c51f74d32ed3edb`，packaging/glibc.spec:40（tip.patch:34）。输入 `-Wl,--gc-sections` 先经 `s/,--gc-sections//g` 变为 `-Wl`，后续 `s/-Wl,--gc-sections[[:space:]]*//g` 已无法匹配。raw/macro_probes.txt:54–61 保存实际 sed 输入和输出；:75 为本机 GCC 对裸 -Wl 的拒绝诊断。该探针使用 --version，进程退出码恰为 0（:68），所以这里引用诊断而不谎称进行过失败链接。

预期后果：包含这种单独 gc 参数的 GCC/Clang 驱动调用被损坏；合并为 -Wl,-z,relro,--gc-sections 的输入在该探针中保留为 -Wl,-z,relro。不能只测试一种拼接写法。本轮尚停在宏递归，没有证据称它已经运行到此处，故不把 P5 计入当前直接根因。推荐完整参数过滤，见 4.4。

### P6 — LLVM 默认 pack-relative-relocs 未区分目标/实际链接器（重要，预防性）

项目 `platform/upstream/llvm@ae582c43c3c56e0c6330ee9f687ad687a1d50e3a`；packaging/llvm.spec:355–361；tip.patch:28 新增原文：

    355: cat >> %{buildroot}/%{_prefix}/bin/clang.cfg << EOF
    356: -target %{_host}
    357: -resource-dir %{_prefix}/%{_lib}/clang/%{llvm_version}
    358: -Wl,-z,nostart-stop-gc
    359: -Wl,-z,pack-relative-relocs
    360: -Wl,--as-needed
    361: EOF

clang.cfg 限定了使用 Clang 驱动的场景，因此不能说 GCC 会直接读取该文件。但同一 Clang 也可使用 GNU ld；这里没有按实际链接器/目标能力决定是否加入 pack-relative-relocs。

证据使用目标 manifest 的 binutils revision `518d2e0089ccf79dd8de973276207d3aa638df11`（raw/manifest.xml:24）。其 ARM32 armelf_linux_eabi.sh:1 包含 armelf_linux.sh，后者完整 :1–24 没有 dt-relr.sh，armelf.em 也未添加该 -z 分支；elf.em:1105–1113 对未处理的 -z 调用 queue_unknown_cmdline_warning，ldmisc.c:684–690 对普通情况输出 ignored 警告、fatal_warnings 情况输出 unsupported option 错误。相关固定源码都在 raw/sources/binutils/ld/。因此 LLVM+GNU ld 的 ARM32 场景不应无条件传入该选项；遇 fatal-warnings 会使兼容性检查失败。此为代码路径静态结论，未在本轮 ARM 链接器上执行重现。

**不是所有 GNU ld 都不支持**：同 revision 的 aarch64linux.sh:1 已包含 dt-relr.sh，后者 :9–13 明确处理 pack-relative-relocs/nopack-relative-relocs。ld.texi:1613 仍只写 i386/x86-64，不能单凭这条文档误报 AArch64 不支持。本报告优先采用实现代码。

推荐将此优化从通用 clang.cfg 移至明确选择实际链接器/目标、且已验证加载器支持 RELR 的配置；只有能力探测成功才加，不能仅判断“编译器是 clang”。三组合预期：GCC+GNU ld 不受 clang.cfg 影响；LLVM+GNU ld 的不支持目标不收到该参数；LLVM+lld 在已验证目标按明确政策启用。若要求三组合严格一致且尚无 RELR 运行验证，先保持各组合原有非 RELR 行为更容易验证。副作用是未启用组合体积可能较大；不能用全局屏蔽未知选项警告代替能力判断。

当前 22 条失败没有证据由 P6 导致；LLVM 自身报表三架构成功（raw/report_combined.html:804），也不能证明其安装的默认配置适用于全部下游链接场景。

### 5.1 排除一个错误归因：--undefined-version 并非 lld 专属

raw/commits/pam/tip.patch:14 声称 GNU ld 不接受该选项，但固定 binutils 源码 raw/sources/binutils/ld/lexsup.c:415 定义了它，:1159–1161 设置 allow_undefined_version=true。更直接的本轮证据是 raw/logs/succeeded/x86_64/zlib.log:376：GCC 实际共享链接带 -Wl,--undefined-version，:786 正常 finished。因此不能把 pam/tiff/zlib 的这项参数一律判为 GCC/GNU ld 编译失败原因。

它会放宽版本脚本引用未定义符号的检查，和 --allow-shlib-undefined 不是同一个选项。本文没有建议全局 --allow-shlib-undefined；pam/tiff 推荐修正测试，保持正式版本表检查严格。zlib 在本检查范围记“未发现专属选项兼容缺陷”，不据此声称宽松版本策略没有副作用。

### 5.2 建议修复/验证顺序

1. 先修 pam/tiff 的新增宏条件及无效版本脚本探测，同时比较导出版本/隐藏符号，避免“能编过但 ABI 丢失”。
2. 取回本轮 buildconfig、rpm --showrc 与原始 generated spec，确认 GCC/glibc 递归展开链；按 4.3/4.4 修存在性及过滤，特别注明 glibc 宏问题早于本 tip。
3. 在三种组合及实际执行架构下做 spec 展开/探测测试，再做包构建和消费者 ABI/运行测试。GCC/glibc 既有工具链 override 的含义需保留并单独核对要求。
4. 对 LLVM 安装后的默认 clang.cfg 做真实 linker/target 能力检查和加载器 RELR 验证，再决定 P6 的配置范围。本任务未执行这些构建或运行测试。

## 观察（未验证）

- GCC/glibc 本轮递归极可能与提交里的 build_ldflags 自引用有关，因离线最小机制和诊断一致；但缺少本轮完整宏表/展开跟踪，不能排除环境中另一条递归。故第 2 节归因仍是“无法判断”，没有把“修完必过”当成结论。
- pam/tiff 的新 %if 已直接定位；toolchain_is 是不存在、返回非数值，还是被环境覆盖，具体运行时定义未获取。只证实新增条件在本轮无法解析。
- LLVM tip 同时新增全局 --as-needed（llvm.spec:360、tip.patch:29），GNU ld/lld 都支持；它可能改变 DT_NEEDED/依赖装载，某些程序行为是否改变未做运行验证，不计为本轮错误或专属选项缺陷。
- elfutils、keyutils、libtirpc 的版本表删项，qemu-accel 的 tar 路径变动，以及 zlib 宽松版本策略，没有进行完整 ABI/运行行为等价测试；“未发现本检查范围问题”不等于“行为不变”。
- 参照成功日志不能作为同 Base 控制实验，也不能证明 11 月 10 日 reference 的历史解析值。尚未取得不可变 Base 归档、相同 revision 的控制构建或三组合重构验证。

交付限制核对：analysis.md 为 UTF-8 纯文本且小于 300 KB；22 份 evidence 各小于 30 KB；deliver 中只有 .md/.txt/.tsv，无压缩包或脚本。原始下载、固定 revision 源码、探针和获取清单保留于 raw。没有运行 GBS/package 构建。
