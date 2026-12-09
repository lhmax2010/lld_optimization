# Kernel K1 探针内网执行指南

此目录提供两个独立的 Tizen Linux 6.12.80 ARMv7l GBS 实验，以及已有 K1-A 静态证据的只读复验。工具链门禁为 Clang 和 LLD 22.1.8。现场提供已成功使用的 Kernel 源码、GBS 配置和匹配的 SDK RPM。支持 Python 3.10 和 3.11。

## 获取与检查

```bash
BASE="$HOME/orderfile-kernel-k1"
mkdir -p "$BASE"
git clone --no-tags --single-branch --branch delivery/kernel-k1-probes \
  https://github.com/lhmax2010/lld_optimization.git "$BASE/probes"
git -C "$BASE/probes" config remote.origin.pushurl /dev/null
git -C "$BASE/probes" rev-parse HEAD
cd "$BASE/probes/Orderfile/kernel-k1-probes"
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

入口读取源码版本、Git HEAD 和 Makefile SHA，使用 SDK RPM 中已准备的 Kbuild 目录编译。SDK 必须为 6.12.80 ARMv7l 的 arm-rpi4-linux-kernel-devel，包含 `Module.symvers`、`Makefile` 和 `include/config/auto.conf`。脚本检查 RPM SHA256、内容清单及 guest 实际安装 RPM 的文件摘要和完整性。如果同名 SDK 被仓库选择器换掉，实验失败。源码能否与 SDK 对应，由接收方按既有 K1-A 构建记录确认。入口不接收 SRPM、Common checkout 或 handoff.json。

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

工具为每个探针生成研究 spec，使用 `%setup -q -c -T` 和逐项 `Source100+`。台架不需要任何输入源码 tar.gz。每个 Source 在隔离 Git staging 和 `GBS Root/local/sources/<dist>/<NVR>/` 中都有对应文件，RPM `%prep` 通过实际 `%{SOURCE…}` 路径复制并验 SHA。结果 RPM 中的 Source 清单会再次核验。SDK 单独加入本地小仓库，其他依赖继续由已有 GBS 配置解析。

| 入口 | 实验内容 | 验收范围 |
|---|---|---|
| `build-module.sh` | 两个 TU 各有一个同名局部函数。复用相同对象，执行 unordered、AB、BA 三个 `ld -r`。 | 对象闭包、实际命令、Map/ELF 节内位置、EHABI 段和 `.ko` 字节检查。模块运行未执行。 |
| `build-temporal-probe.sh` | 对 `right.c` 运行普通 Kbuild 和 `-fprofile-generate -ftemporal-profile` 对照。 | 实际 IR、汇编、ET_REL、Profile sections、timestamp hook 及重定位。Runtime 未链接，profraw 未采集。 |

成功结果在各 GBS 根的 `result/`。保留私有 `INPUTS.json`、`build.conf`、`k1.spec`、研究 RPM、命令及日志。实际依赖记录为 guest 安装包、Source RPM、RPM header 标识及工具所属包，附 `clang`、`ld.lld`、`llvm-ar`、`llvm-readelf` 的实际 SHA。此记录不包含未获取的依赖 RPM 字节。失败查看对应根的 `STATE.json` 和 `k1-probe/gbs.log`，保留旧根，使用新根重试单路。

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
