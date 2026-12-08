# Kernel K1 内网 GBS 构建指南

本任务包验证 Tizen Linux 6.12.80 ARMv7l 的普通 C 函数重排、模块 `ld -r` 对照和 Temporal 插桩 ABI。全部 ARM32 构建由 GBS 执行。包内包含冻结 K1 补丁与夹具、接收方配置模板、构建入口、Common Adapter 和证据回收工具。设备、刷机、QEMU System、内核 Runtime 以及运行性能不在本次执行范围内。GBS 如需 ARM user-mode 仿真，请使用内网已批准的 GBS 环境。

## 1. 安装 v2

v2 默认使用 `FRESH_BASELINE` 和 `CONTENT_VERIFIED`。安装阶段只从 GitHub 获取固定的 Common 交付提交 `4ee3dc4d320237a330da12f091de0fe1d152b5c4`，并校验 Git 中的三个文件及实际工作区文件的原有 SHA256。原 Common 提交 `400fc152f1ff0164ab6de38778fabdb542f1e590` 记录为来源，`original_git_identity_verified` 为 `false`。安装无需原始身份包、GBS 或 Kernel 输入。

```bash
set -euo pipefail
BASE="$HOME/orderfile-kernel-k1"
mkdir -p "$BASE"
git -c credential.helper= clone --no-tags --single-branch \
  --branch delivery/kernel-k1-intranet-v2 \
  https://github.com/lhmax2010/lld_optimization.git "$BASE/delivery-v2"
git -C "$BASE/delivery-v2" config remote.origin.pushurl /dev/null
git -C "$BASE/delivery-v2" rev-parse HEAD
cd "$BASE/delivery-v2/Orderfile/kernel-k1-intranet"
sha256sum -c SHA256SUMS
./setup-k1-intranet.sh --workspace "$BASE" --config handoff-v2.json
```

将 `rev-parse HEAD` 的输出与交付通知中的完整提交核对。全新目录也可省略 `--config handoff-v2.json`，直接初始化 `handoff.json`。已有 v1 工作区请使用不同的 JSON 文件名。设置脚本会复用本工作区内符合锁定身份的 `common-delivery`。可用 `--common-checkout inputs/common-delivery-v2` 为新的 v2 配置指定另一目录。设置脚本只读复核已有配置，缺少配置时才写入。

内网工作机仅允许 clone、fetch、pull 和本地操作。构建、配置、源码及证据均留在内网，严禁上传。

## 2. 现场生成并锁定新的 GBS 基线

默认使用接收方的三个现有输入。脚本从指定 commit 读取 Kernel Git 对象，应包含完整提交 `42aeefac58edeb081aff440f0b60be71cbe49755`。源码工作树无需切换，也不会被重写。

| 输入 | 默认位置 |
|---|---|
| Kernel Git | `~/Toolchain/codes/linux-rpi` |
| GBS 配置 | `~/Toolchain/llvm_upgrade/lld-linker/LLD_Optimization/gbs.conf` |
| 原始发布配置来源 | `~/Toolchain/arf/aarch64_options/rpms/kernel_Os_lld/arm-rpi4-linux-kernel-devel-6.12.80-0.armv7l.rpm` |

已匹配的参考 SDK RPM SHA256 为 `bd074cebe72d5c92981933fa9c696d3cc388e4a4cb42eeddfcf1261c9c4df763`，仅用于提取并核验原始 ARM 非 RT 发布 `.config`。脚本会从项目 Git 与现有配套仓库重新生成本次使用的 SRPM 和 SDK。历史 SRPM SHA 和历史离线依赖仓库仅属于严格历史模式。

宿主机沿用现有 GBS 和 ARMv7l worker。新增主机工具依赖为 `xz` 与 `createrepo_c`，后者用于把本次实际依赖 RPM 建立为离线仓库。脚本使用现有共享锁和批准的 UTC 窗口。下列四个值由接收方输入，每次使用新会话名。可按调度增加 `--jobs` 或 `--timeout`，超时单位为秒。

```bash
read -r -p '现有 heavy-stage 锁路径: ' K1_HEAVY_LOCK
read -r -p '现有 GBS 锁路径: ' K1_GBS_LOCK
read -r -p '批准窗口 UTC 起点 (ISO 8601): ' K1_WINDOW_START
read -r -p '批准窗口 UTC 终点 (ISO 8601): ' K1_WINDOW_END
RUN=k1-fresh01
./prepare-fresh.sh --config "$BASE/handoff-v2.json" --session "$RUN" \
  --heavy-lock "$K1_HEAVY_LOCK" --gbs-lock "$K1_GBS_LOCK" \
  --window-start "$K1_WINDOW_START" --window-end "$K1_WINDOW_END"
```

准备阶段先使用接收方 GBS 配置运行轻量 guest 探针，核验 Clang 和 LLD 22.1.8、实际工具 SHA 和 RPM 安装清单。脚本复制本次实际解析的 buildconf，从活跃 GBS 缓存取得已安装依赖及其 RPM SHA，随后使用该离线快照与正常 Kernel spec 执行原生 GBS 构建。新的 Baseline Kernel RPM、SRPM 和 SDK 留在本次会话的输入证据中。新 SDK 配置须符合原始发布配置，编译器版本字段适用同一例外。再把新 SDK 加入本次离线仓库并分别锁定 Kernel 和模块 guest。之后正式构建以离线仓库、工具 SHA 及准确的角色安装清单为门禁。

成功会生成 `$BASE/handoff.fresh.json`，无需手工填写 RPM 或工具锁。它引用 `inputs/fresh-$RUN/FRESH_INPUTS.json`、本次原生 RPM 与实际依赖快照。已安装 RPM 的文件若位于另一个现用缓存，可提供 `--rpm-cache 路径`。缺失或同一 RPM 身份存在不同字节时，准备会列出对应包并停止。若现场的 SDK 或 GBS 路径不同，可使用 `--reference-sdk`、`--gbs-config` 和 `--kernel-checkout` 提供实际位置。

### 可选严格模式

- `HISTORICAL_REPRODUCTION` 保留原 SRPM、发布 spec、SDK、发布配置和历史依赖的哈希门禁。旧 `handoff.json` 未声明构建模式时仍按历史模式解释。可继续用冻结 v1 指南准备历史输入。
- `STRICT_GIT_IDENTITY` 接受真实原 Common checkout 与三个哈希，适用于任何一种构建模式。已有严格配置可继续使用。首次配置可给 setup 传入 `--mode STRICT_GIT_IDENTITY --common-checkout /获准的原始Common目录`。旧配置未声明 Common 模式时仍为严格模式。

## 3. 预检和四臂构建

采用新会话名。始终按原顺序非阻塞获取两个共享锁，检查无其他 GBS 作业，检查 I/O full avg60 ≤ 20、MemAvailable ≥ 10 GiB。Kernel 构建及结果所在文件系统均要求至少 80 GiB 可用。模块和探针门禁为 50 GiB。预检结果只代表该时刻，实际构建会重新检查。

```bash
cd "$BASE/delivery/Orderfile/kernel-k1-intranet"
CFG="$BASE/handoff.fresh.json"
RUN=k1-fresh01
./preflight.sh --config "$CFG" --session "$RUN"
./build-kernel.sh A0 --config "$CFG" --session "$RUN" --plan
./build-kernel.sh A0 --config "$CFG" --session "$RUN"
./build-kernel.sh A1 --config "$CFG" --session "$RUN"
```

`--plan` 会展开并校验 SRPM、生成 spec、解析 NVR、打印 GBS 参数后退出。临时演练路径在退出时清理。实验 A0 使用与矩阵相同的本次 SRPM 和发布配置，通过正常 Kbuild `zImage` 入口构建。原生 GBS Baseline RPM 单独保存，供输入与包装核验。A0 的 Kbuild 补丁关闭局部 function sections 与 Orderfile，只保留日志和 Map 采集。A1、AB、BA 使用同一 GBS worker 和同一绝对 Kbuild 对象目录。A1 开启 BCD TU 的 function sections。AB、BA 分别将 `_bcd2bin` 和 `_bin2bcd` 正反排序。完成 A1 入口即生成三个 arm。也可使用以下任一 arm 作为首次入口。矩阵已有成功回执时会重新验收并返回该 arm 路径。

```bash
./build-kernel.sh AB --config "$CFG" --session "$RUN"
./build-kernel.sh BA --config "$CFG" --session "$RUN"
```

矩阵重跑 Kbuild 所需的中间与最终 vmlinux 链接，保留各 pass 的真实 LLD argv、输入 archive/object SHA、成员顺序、编译命令 SHA、生成的 kallsyms/BTF/version 对象和独立 Map。对 A1/AB/BA，编译闭包必须一致。kallsyms 额外 pass、地址和生成对象允许按真实结果变化。最终检查使用完整符号表、ET_REL 输入、生成的 linker script、Map、System.map、EHABI、Thunk 和特殊节。证据 RPM 中保存研究构建的 `vmlinux`、`Image` 和 `zImage`，采用专用 research 包名和证据路径。产品发布、可刷机镜像及完整 Kernel RPM 打包验收留待后续阶段。

## 4. 双 TU 模块与 Temporal ABI

```bash
./build-module.sh --config "$CFG" --session "$RUN"
./build-temporal-probe.sh --config "$CFG" --session "$RUN"
./validate.sh --config "$CFG" --session "$RUN"
```

模块从同一锁定 SDK 和两份真实 TU 生成。两个 TU 各有一个独立 `k1_local`。Orderfile 只列明两个唯一的全局普通函数。Kbuild 正常生成 `.ko`，保留 unordered/AB/BA 的 `-r` 最终命令、Map、重定位、EHABI 和对象。对照的验收条件是同输入、仅切换 Orderfile、实际 ELF 字节及函数坐标一致。加载、初始化、卸载和 ftrace 均保留为未执行。

Temporal 采用 control/Temporal 双路 Kbuild。后者仅对 `right.c` 加 `-fprofile-generate -ftemporal-profile`，输出实际 IR、ARM 汇编、ET_REL、Profile section、未定义符号和时间戳重定位。ABI 探针不链接任何内核 Profile Runtime。真实内核 profraw、SMP/IRQ 并发安全、导出协议和功能化 unwind 均未验证。已有 LLVM 22.1.8 源码证据中的 `__llvm_profile_set_timestamp(uint64_t *)`、32 位 ARM lowering、计数器、raw 头及 Build ID 约束须在未来 Runtime 实验中分别验证。

## 5. 输出、失败恢复与回收

成功目录在 `results/$RUN-A0`、`results/$RUN-matrix`、`results/$RUN-module`、`results/$RUN-temporal`。每个有 `INPUTS.json`、`GBS_ARGV.json`、`RESOURCE_PREFLIGHT.json`、`gbs.log`、`k1.spec`、研究 RPM、`evidence/`、`VALIDATION.json` 和 `SHA256SUMS`。验证通过后同文件系统原子发布。缺任一 lane 时以对应 lane 的实际状态为准。

失败后保留 `results/$RUN-*.attempt` 的状态与日志及原始专用 GBS 根。先查看失败阶段与输入哈希，确认相关 GBS worker 已退出。使用新会话名和新专用根重跑所需 lane。若需要清理旧根，先按主机管理流程确认归属与无活动挂载。工具不递归清理旧根或共享目录。资源锁忙、I/O 超限、输入不一致、GBS worker 覆盖或静态验收失败时，不继续出具成功回执。

```bash
./collect-results.sh --config "$CFG" --session "$RUN" --destination "$BASE/collection-$RUN"
(
  cd "$BASE/collection-$RUN"
  sha256sum -c SHA256SUMS
)
```

`KERNEL_K1_INTERNAL_EVIDENCE.tar` 用于获准的内部证据流转，可能含内部路径、GBS 日志、Release ELF 和命令。不要公开传输。配置文件、凭据、离线仓库与内核源不进入回收包。`KERNEL_K1_REDACTED_SUMMARY.json` 只导出状态、固定夹具名称、数量、尺寸与证据清单摘要，不含绝对路径、配置、完整 argv 或日志。两份结果均留在内网，供获准的内部审核。外部依赖应从批准的内网来源取得。

构建和真实产物验收由内网运行后完成。历史构建数据和原始实验材料不随此分支分发。v2 离线回归可用以下命令重跑。

```bash
python3 -B tests/offline.py
python3 -B -m unittest discover -s tests -p 'test_*.py'
```
