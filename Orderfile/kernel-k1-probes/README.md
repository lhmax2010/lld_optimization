# Kernel K1 探针内网执行指南

此目录提供两个独立的 Tizen Linux 6.12.80 ARMv7l GBS 实验，以及已有 K1-A 静态证据的只读复验。工具链门禁为 Clang 和 LLD 22.1.8。现场提供已成功使用的 Kernel 源码、GBS 配置和匹配的 SDK RPM。支持 Python 3.10 和 3.11。

## 获取与检查

```bash
BASE="$HOME/orderfile-kernel-k1"
mkdir -p "$BASE"
git clone --no-tags --single-branch --branch delivery/kernel-k1-probes-resume-artifacts \
  https://github.com/lhmax2010/lld_optimization.git "$BASE/probes-resume-artifacts"
git -C "$BASE/probes-resume-artifacts" config remote.origin.pushurl /dev/null
git -C "$BASE/probes-resume-artifacts" rev-parse HEAD
cd "$BASE/probes-resume-artifacts/Orderfile/kernel-k1-probes"
sha256sum -c SHA256SUMS
python3 -B -m unittest discover -s tests
```

将输出的完整提交与发布通知核对。内网只允许 clone、fetch、pull 和本地操作。源码、SDK RPM、GBS 配置和实验结果均留在内网。

GBS 构建宿主需要已有的 ARMv7l worker、可正常使用的 GBS 执行权限、Git、RPM 工具、`cpio`、`createrepo_c`、`timeout`、`pgrep` 和 Python ≥ 3.10。若安装了 GBP 的 Python 模块，可通过 `K1_TEST_GBP_PYTHON=/usr/bin/python3 python3 -B -m unittest discover -s tests` 一并运行 GBP 导出与 RPM `%prep` 测试。

## 指定现场输入

以下命令接收绝对路径。SDK SHA256 使用原内网验收记录中的预期值。

```bash
read -r -p '已成功构建的 Kernel Git 源码目录: ' KERNEL_SRC
read -r -p '该次构建的 GBS 配置文件: ' GBS_CFG
read -r -p '与该次构建匹配的 kernel-devel RPM: ' SDK_RPM
read -r -p 'SDK RPM 已核验的 SHA256: ' SDK_SHA256
ARGS=(--kernel-src "$KERNEL_SRC" --gbs-config "$GBS_CFG" \
      --sdk-rpm "$SDK_RPM" --sdk-sha256 "$SDK_SHA256")
```

入口读取外部 Kernel 工作树的版本、Git HEAD 和 Makefile SHA，用于身份记录。GBS spec 只传入探针 Source 和 SDK 路径，两个探针通过 `make -C "$sdk"` 使用 SDK RPM 中已准备的 Kbuild 目录编译。SDK 必须为 6.12.80 ARMv7l 的 arm-rpi4-linux-kernel-devel，包含 `Module.symvers`、`Makefile` 和 `include/config/auto.conf`。脚本检查 RPM SHA256、原始 RPM 与 guest 安装 header 的 NEVRA/文件路径/摘要算法/摘要清单和 guest 完整 `rpm -V --nodeps --noscripts`。如果同名 SDK 被仓库选择器换掉，实验失败。源码与 SDK 的对应关系由接收方按既有 K1-A 构建记录确认。上述外部输入适用于正常构建和严格恢复。

## 独立执行两个实验

先检查实际 spec 和 Source 文件清单。计划只做 staging 及 `rpmspec`，输出 `PLAN_ONLY`。

```bash
./build-module.sh "${ARGS[@]}" --build-root "$BASE/gbs-module-01" --plan
./build-temporal-probe.sh "${ARGS[@]}" --build-root "$BASE/gbs-temporal-01" --plan
```

在获准的内网构建窗口逐个执行。每次采用全新根目录。共享构建机如有既定锁，通过重复的 `--shared-lock 绝对路径` 按原顺序传入，锁忙立即退出。脚本同时检查活动 GBS、磁盘 ≥ 50 GiB、可用内存 ≥ 10 GiB 和 I/O full avg60 ≤ 20。默认 4 个 Kbuild job、单个 GBS worker、1800 秒超时，可用 `--jobs` 和 `--timeout` 调整。

```bash
./build-module.sh "${ARGS[@]}" --build-root "$BASE/gbs-module-01"
./build-temporal-probe.sh "${ARGS[@]}" --build-root "$BASE/gbs-temporal-01"
```

工具为每个探针生成研究 spec，使用 `%setup -q -c -T` 和逐项 `Source100+`。每个 Source 在隔离 Git staging 和 `GBS Root/local/sources/<dist>/<NVR>/` 中都有对应文件。RPM `%prep` 通过实际 `%{SOURCE…}` 路径复制，再用 Python 流式校验清单格式、完整文件集和 SHA256，兼容 coreutils 6.9。结果 RPM 中的 Source 清单会再次核验。SDK 单独加入本地小仓库，其他依赖由已有 GBS 配置解析。

### 宿主归档读取权限

`rpm -V` 的第三位 `?` 表示无法执行文件摘要检查，`5` 表示摘要不匹配。只允许 SDK 根目录下 `.config.old`、`arch/arm/vdso/vdso.so` 和 `arch/arm/vdso/vdso.so.dbg` 的绝对路径出现纯 `..?......`。真实不匹配、其他状态位、路径或 stderr 均失败。待补验的路径记录在 guest 私有 `evidence/sdk-rpm-verify.json`，此刻状态为 `PENDING_HOST`。

宿主在 GBS 完成后使用本次唯一保留的 `scratch.armv7l.*` worker，读取待补验的实际文件，并核对原 SDK RPM header 中的摘要。`--sdk-host-sudo` 只授权这些 SDK 摘要读取。有效 buildconf 优先以普通用户读取，遇到权限错误且指定 `--host-archive-sudo` 时才使用 `sudo -n` 只读获取。宿主从一次稳定读取的原始字节写入 `result/build.conf`，记录 `buildconf_sha256` 和 `buildconf_access`。文件缺失、符号链接、重读失败或读取过程中文件发生变化时，发布失败。

GBS 输出 RPM 从该构建根的本地仓库读取，以普通用户完成快照、RPM 解包及校验。`k1.spec`、`INPUTS.json`、`gbs.log` 和两份 Source 清单来自调用方的构建记录，继续按普通用户权限读取并绑定 SHA。ELF、Map 和工具链证据来自 RPM 内容。两个入口均以普通用户执行。

### 已成功构建的 K1-B/K1-C 继续验收

构建曾因宿主归档权限在 GBS 成功后退出时，保留原 GBS 根、worker、本地 RPM、日志和输入记录。`--resume` 接收相同源码、配置、SDK RPM 和既有 SDK SHA256，并重新核查外部工作树身份。原 GBS 成功回执按原始哈希复验。对 `8f9c59c2` 没有退出码回执的失败归档，使用同一根、同一探针的 GBS 成功日志和现有 RPM 作为准入证据。解析 GBS 2.0.1 日志时仅在内存移除 ANSI SGR，归档和 SHA256 使用原始字节。旧归档中的 RPM、日志、`INPUTS.json` 和 spec 副本如存在，均要求字节与对应证据一致。`3cc73e4a` 的 manifest 和完成回执继续兼容。

通过准入后，入口重新检查已锁定的输入、SDK、Source、ELF 和完整 Validator，并在临时目录完成归档后发布 `result/`。`--resume` 不启动 GBS，也不重新编译。以下命令分别用于已成功生成 RPM 的探针。

```bash
read -r -p '第三次 K1-B 的原 GBS 构建根: ' K1B_ROOT
./build-module.sh "${ARGS[@]}" --build-root "$K1B_ROOT" --resume \
  --sdk-host-sudo --host-archive-sudo

# 仅在 K1-C 已经有成功 GBS 构建及证据 RPM 时执行。
read -r -p '已有 K1-C 的原 GBS 构建根: ' K1C_ROOT
./build-temporal-probe.sh "${ARGS[@]}" --build-root "$K1C_ROOT" --resume \
  --sdk-host-sudo --host-archive-sudo
```

两项 sudo 权限按各自实际获准的范围传入。具备直接读取权限时可省略对应选项。有既定构建锁时继续提供相同的 `--shared-lock`。失败时保留原根，并检查 `STATE.json` 和 `k1-probe/gbs.log`。成功后的 `result/VALIDATION.json` 记录 `gbs_completion`、`rpm_sha256`、`buildconf_sha256` 及 `sdk_integrity`。未完成 GBS 或缺失证据 RPM 的根需要通过上节命令在独立的新根构建。

### 外部 Kernel 工作树无法复验时

`--resume-artifacts-only` 复用 `INPUTS.json`、原 GBS 配置的有效副本 `k1-probe/gbs.conf` 和构建时保留的 SDK RPM 副本，核验其锁定 SHA256 和 SDK header。若给出 `--gbs-config`，同时验证原配置 SHA256。省略时保留原 SHA256，标记 `NOT_REVERIFIED`。该模式仍复验 GBS 完成证据、Source、SDK、ELF、Map、EHABI 和 buildconf，并运行完整 Validator。工件全部通过时只发布 `PASS_ARTIFACT_CHECKS`，并记录 `provenance.status=INCOMPLETE`、`source_reverification=UNAVAILABLE` 以及原始 Kernel Git、版本和 Makefile SHA256。原日志、RPM 和输入清单保留原字节，两种恢复模式都不会启动 GBS。

对于第三次 K1-B 的归档错误，已获准非交互 sudo 只读检查时可直接运行下面的命令。入口在 `$HOME/orderfile-kernel-k1` 下最多两层查找唯一保留了旧归档 RPM 副本的未发布 K1-B 根，发现零个或多个时停止。若既定锁需要显式传入，仍通过 `--shared-lock` 沿用。

```bash
receipt=$(./resume-k1b.sh) &&
  result=$(python3 -c 'import json, sys; print(json.load(sys.stdin)["result"])' <<< "$receipt") &&
  ./extract-summary.sh --input "$result"
```

已知精确构建根时，可直接用 `./build-module.sh --build-root "$K1B_ROOT" --resume-artifacts-only --sdk-host-sudo --host-archive-sudo`。K1-C 的工件恢复使用 `build-temporal-probe.sh` 和它自己的原构建根。脱敏摘要保留 `PASS_ARTIFACT_CHECKS` 及证据缺失标记，原始 Git、SHA256 和环境证据留在私有归档。

| 入口 | 实验内容 | 验收范围 |
|---|---|---|
| `build-module.sh` | 两个 TU 各有一个同名局部函数。复用相同对象，执行 unordered、AB、BA 三个 `ld -r`。 | 对象闭包、实际命令、Map/ELF 节内位置、EHABI 段和 `.ko` 字节检查。模块运行未执行。 |
| `build-temporal-probe.sh` | 对 `right.c` 运行普通 Kbuild 和 `-fprofile-generate -ftemporal-profile` 对照。 | 实际 IR、汇编、ET_REL、Profile sections、timestamp hook 及重定位。Runtime 未链接，profraw 未采集。 |

成功结果在各 GBS 根的 `result/`。保留私有 `INPUTS.json`、`build.conf`、`k1.spec`、研究 RPM、命令及日志。实际依赖记录为 guest 安装包、Source RPM、RPM header 标识及工具所属包，附 `clang`、`ld.lld`、`llvm-ar`、`llvm-readelf` 的实际 SHA。`evidence/tools/guest-utilities.version` 记录实际 Bash、Python、RPM、coreutils、tar 和 make 版本。失败查看对应根的 `STATE.json` 和 `k1-probe/gbs.log`，保留旧根，使用新根重试单路。

## 只读复验已有四臂与分析 EHABI

每个 arm 目录提供 `vmlinux`、`System.map`、`bcd.o` 或 `lib/bcd.o`，以及 `vmlinux.map`、`link.map`、`<arm>.map` 或 `links/vmlinux.map` 中任一种。可额外提供 `.config`、`vmlinux.lds`、`Image` 和 `zImage`。其他命名可在本地证据目录用这些标准名做别名。多份同类文件内容不一致时会拒绝。

```bash
read -r -p '已有四臂证据的根目录: ' K1A
mkdir -p "$BASE/private-results"
./validate-k1a.sh --a0 "$K1A/A0" --a1 "$K1A/A1" \
  --ab "$K1A/AB" --ba "$K1A/BA" > "$BASE/private-results/k1a-validation.json"
./ehabi-diff.sh --a0 "$K1A/A0" --a1 "$K1A/A1" \
  > "$BASE/private-results/k1a-ehabi.json"
```

Validator 使用修复后的 LLD Map Parser 读取原 Map，核对 ELF、ET_REL、Map、System.map、EHABI 范围、Initcall、特殊节和 Thunk。手工 GBS 归档可以获得 `PASS_ARTIFACT_CHECKS`，仅表示本次静态工件复验。若四臂都保存了旧工具格式的完整 per-pass link receipts，可加 `--strict-receipts` 复验对象闭包及实际链接参数。

EHABI 工具保留逐臂记录数、BCD 输入 EXIDX 描述字和 REL 重定位，按可唯一识别的函数对照输出记录与相邻范围。识别出的相同描述覆盖仅说明与合并机制一致，实际因果结论仍为 `UNKNOWN`。两者均不构建 Kernel。

## 提取脱敏摘要

```bash
./extract-summary.sh --input "$BASE/private-results/k1a-validation.json" \
  > "$BASE/private-results/k1a-validation-summary.json"
./extract-summary.sh --input "$BASE/private-results/k1a-ehabi.json" \
  > "$BASE/private-results/k1a-ehabi-summary.json"
./extract-summary.sh --input "$BASE/gbs-module-01/result" \
  > "$BASE/private-results/module-summary.json"
./extract-summary.sh --input "$BASE/gbs-temporal-01/result" \
  > "$BASE/private-results/temporal-summary.json"
```

摘要只输出固定状态、预定夹具名和数值。完整验证结果、路径、日志、配置、源码、RPM、ELF 和 Map 不进入摘要。摘要供本地人工审核，内网禁止上传。
