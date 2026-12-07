# Tizen ThinLTO 平台适配：配置实施与最小预检

日期：2026-12-07。研究仓库工作仅限本目录；没有修改 `scm/meta/qb` master、LLVM/Clang/LLD 核心源码、`clang.cfg` 或全局 RPM 宏，没有启动 QuickBuild、连接设备或重做三包完整 A/B。

## 结论

**默认关闭的 Base 配置补丁具备提交平台/QB owner 评审的条件；实验 Unified ARMv7l QuickBuild 尚不具备启动条件（BLOCKED）。** 16/16 组现有 GBS 根 RPM 宏展开通过；小型 ARM 编译链接证明 Clang ThinLTO bitcode 经 LLD 生成 ELF，包级关闭与 GCC 路径保持 native。实际 OBS/QB 配置选择、首轮包 opt-out、Meson 和公开静态归档仍需闭环。此处的 PASS 只指配置机制的局部验证，不是平台或产品验收，也没有新镜像收益数据。

## 1. 当前配置身份与继承

使用既有 QuickBuild 日志中的 SSH 地址，对 `ssh://review.tizen.org:29418/scm/meta/qb` 的 `refs/heads/master` 作只读查询及有界 sparse clone。master 为 `eee2734cef71868814e6e8e625a2118a56e428cc`；Base `project_config` SHA-256 为 `fe00ccfb48579b473a9995d6d83682700b6b750029ac4bcb31cd26d9190ffc35`，Unified 为 `a5abe9c7a6dcf2909799e6bbc6cca6349c2fe94d9cf74132db74eebc30f34086`。身份记录见 `config-draft/identity.json`；本地上游 checkout 保持 clean。两个补丁均通过 `git apply --check`，未应用到上游 checkout。

Base 当前在同一 `Macros:` 块定义 Clang `-Os -ffunction-sections -fdata-sections` 及 `-Wl,--gc-sections`，再由 `_toolchain` 选择 Clang/GCC；`Optflags` 与 `%build_ldflags` 间接消费这些宏。GCC 另有自己的宏，不经 Clang 选项。Base 的 `%build`/`%install` 设置 AR、RANLIB、CC、CXX；Unified 自行覆盖 `%build`，所以 NM 配置需同时覆盖两处。Unified 文件末尾写有 `derived from Tizen:Base`；旧 GBS 根的 `.rpmmacros` 确实含两套最终宏，但**当前 QB 对特定非 master Meta 分支的选择与继承顺序尚未由实际构建证实**。既有 QB 日志出现 `BUILD_META_BRANCH`，不是该变量可由本实验操作者设置的证明。

复核命令：

```sh
GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=5' git ls-remote ssh://review.tizen.org:29418/scm/meta/qb refs/heads/master
git -C experiments/thinlto_platform_adaptation/qb-master rev-parse HEAD
git -C experiments/thinlto_platform_adaptation/qb-master apply --check ../config-draft/base-support.patch
git -C experiments/thinlto_platform_adaptation/qb-master apply --check ../config-draft/unified-experiment.patch
```

## 2. 最小补丁和优先级

- `config-draft/base-support.patch`：仅在 Clang 编译宏追加条件 `-flto=thin`，在 Clang 链接宏追加 `-flto=thin -Wl,--thinlto-jobs=1`。两个条件都要求 `_with_thinlto` 已定义，且 `_lto_disable` 与旧 `_lto_cflags` 未定义。**Base 默认不开启**；GCC 宏原样。`_lto_cflags` 包括定义为空值的旧 opt-out，避免复活历史关闭路径。
- 激活时 `%build`、`%install` 的 NM 条件分支设置 `NM=llvm-nm`。Unified 自有 `%build` 在 `config-draft/unified-experiment.patch` 中同步处理。关闭时不改变原 `optflags`、`build_ldflags` 字节串；新增的条件 shell 语句不设置 NM。
- Unified 草案只在 `%ifarch armv7l` 下定义 `%_with_thinlto 1`，不影响 Base 和其他架构。该开关仅为实验配置，不应合入生产默认；回滚删除这一小段并重建被影响包。
- 显式末尾 `-fno-lto` 仍能关闭编译，合成测试已验证；真实构建系统若重排参数需按包核查。LWE 自带的 `-fno-lto` 保留。没有改变 ThinLTO backend 等级、GC/ICF/RELR/Orderfile 或任何编译优化等级。

草案由 `make_config_draft.py` 从固定 master HEAD 生成，修改 diff 与原件均在 `config-draft/`。重新生成时会拒绝不同 HEAD。

## 3. RPM 宏与实际编译链接验证

`validate_macros.py` 仅将补丁对应宏投影到现有 LWE ARMv7l GBS 根的临时 `.rpmmacros`，在只读 bwrap 根内调用 RPM；没有改 GBS 根。Clang/GCC × 开关开/关 × `_lto_disable` 有/无 × 旧 `_lto_cflags %{nil}` 有/无，**16/16 PASS**，原始命令、输出和判定在 `macro-eval/matrix.json`。全部非激活组合中，原 `__optflags_toolchain`、`optflags`、`build_ldflags` 与候选逐字节一致；激活 Clang 组合编译和链接各有一次 `-flto=thin`，链接一次 `--thinlto-jobs=1`，NM 条件为真。旧根的 RPM 宏展开结果不等同于 QB project_config 解析成功。

`probe_toolchains.py` 在同一个只读根运行四个小型 C 目标，保留完整编译/链接 argv、strace `execve` 和产物哈希于 `toolchain-probes/`：

| Case | 编译对象 | 链接 | 实际 linker | 结果 |
|---|---|---|---|---|
| Clang + project opt-in | LLVM IR bitcode | ARM ELF32 DSO | `ld.lld` | PASS |
| Clang + `_lto_disable` | native ARM ELF32 | ARM ELF32 DSO | `ld.lld` | PASS |
| Clang opt-in 后末尾 `-fno-lto` | native ARM ELF32 | ARM ELF32 DSO | `ld.lld` | PASS |
| GCC + project opt-in | native ARM ELF32 | ARM ELF32 DSO | GNU linker | PASS，未注入 ThinLTO |

四组退出状态均为 0。Clang 探针的 `execve` 显示入口 `/usr/bin/armv7l-tizen-linux-gnueabi-clang` 最终执行 `/emul/usr/bin/clang-22` 并调用 `ld.lld`；本次对同根 `/emul/usr/bin/clang-22` 和 `/emul/usr/bin/lld` 重新计算的 SHA-256 分别为 `796d9c4650490199a50af32f3f1d56aa5e37f5516b6c6f959d4995dcd016325f` / `9ecd1893b14dd19d8ffb8b582e48c1a4f1019b45019e1851e227c55b9ba57405`。这里验证的是最低限度 bitcode→LLD 后端链路；三包既有完整 A/B 与 Tizen Clang/LLD 22.1.8 身份另见 `../thinlto_platform/REPORT.md`，并未重复运行。本次小探针尚未独立捕获内部 ThinLTO backend 临时文件；完整包级 backend 证据沿用既有实验，不把小探针单独说成全平台 backend 覆盖。

## 4. 构建系统和归档预检

- **libtool 合成预检 PASS**：显式 `--tag=CC`、`NM=llvm-nm` 时 bitcode 对象编译和共享库链接均成功。实际 libtool 包未构建。
- **Meson BLOCKED**：现有根无 Meson 可执行文件；未安装工具、未更换构建根。需要在被选首轮 Meson 包的既有构建环境中验证编译和最终链接参数传播。
- **公开静态归档 FAIL/需隔离**：`llvm-ar` 可创建 bitcode `.a`，`llvm-nm` 可读；GNU `nm`、`strip -g` **虽返回 0，仍打印 `file format not recognized`，且 GNU nm 未列出符号**。不能靠退出码宣称兼容。首轮公开 `.a`/`.o` 生产包必须保持 native 或明确 opt-out，直到真实打包及消费者合同完成。对现有 LWE GBS 缓存的有界 480 RPM 查询找出 57 个归档/可重定位文件条目、8 个 RPM 名称，见 `compat-precheck/archive-package-candidates.csv`；这不是完整 Unified 范围清单。

合成预检命令与日志在 `compat-precheck/`，结论在 `compat-precheck/summary.json`。

## 5. 弱符号消费者与 ABI

既有 7.0.6 libphonenumber 和 1.5.11 LWE 包级 ThinLTO A/B 均发生弱动态导出减少，严格 ABI 仍 **FAIL**（`../thinlto_platform/REPORT.md`）。本轮只对已有 Baseline 1247737 headed ARMv7l 镜像作有界只读抽查：从 rootfs 中提取六个直接或相关消费者 ELF，检查其 `DT_NEEDED`、`.dynsym` 未定义符号及 `.rodata` 中的候选名称；原始哈希和结果见 `consumer-check/result.json`。镜像 rootfs SHA-256 为 `5fd26cb6344603ad62b297c86cf3f1b31b45ee51373d1d31c3b5a86ec09517c6`，只保留在本地工作区，未纳入 GitHub 交付。

所检查的直接 `DT_NEEDED` 消费者没有对旧实验消失符号的静态未定义引用；这是**有限阴性结果**。libphonenumber 镜像版本同为 7.0.6-1，但源码内容身份未证明等同实验输入。更重要的是镜像 LWE 为 **1.6.0-1**，旧 ThinLTO A/B 是 **1.5.11**，因此该镜像不能用于关闭旧 LWE 的消费者 ABI 风险。`dlsym`、插件、SDK、其他 profile/镜像及未来消费者均未覆盖。

C3 类型复核另发现 LWE common 旧实验消失清单中有一个 **WEAK DEFAULT OBJECT**，位于 `.data.rel.ro`，而非函数/vtable：`_ZZNKSt7__cxx1112regex_traitsIcE16lookup_classnameIPKcEENS1_10_RegexMaskET_S6_bE12__classnamesB5cxx11`。证据为 `consumer-check/c3-object-exception.json`。这修正了独立评审中“全为函数/vtable/thunk”的概括；是否属于对外 ABI 由组件 owner 判断。在此之前 LWE 维持 native/opt-out，不能因 C1 阴性而放行。

## 6. 状态和下一步

详细逐项状态见 `STATUS_MATRIX.csv`。当前可提交 **默认关闭的 Base 支持补丁** 给配置 owner 评审；Unified 激活补丁只保留在实验分支草案。首轮实验 QB 的最小输入、回滚、初始 opt-out 及日志分类见 `QB_IMPLEMENTATION.md`。

启动 QB 前必须确认非 master meta 配置选择和实际继承，物化包级 opt-out 并确定所有公开静态归档交付者，验证 Meson 传播，以及证明实际 Unified ARMv7l worker 使用固定 Tizen Clang/LLD。匹配 LLD-only Baseline 的源码、依赖、其他优化开关、Accelerator 和构建宏仍需固定。现有 Base QB 工具链问题由独立渠道处理，本轮没有重复调查。

**本轮判断：配置机制局部 PASS；上游配置尚未提交评审；实验 QuickBuild 启动 BLOCKED；ThinLTO 平台适配未完成；产品默认启用 NO-GO。** 没有新的包、RPM、镜像或运行时收益数据。保留原三包包级 A/B 的实际数据与严格 ABI 结论，不把本轮合成验证外推为全平台兼容。
