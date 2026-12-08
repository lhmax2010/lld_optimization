# Kernel K1 内网只读部署指南

本分支交付冻结 Common 的三个 Python 依赖文件及部署入口。K1 构建脚本由独立的 `delivery/kernel-k1-intranet` 分支交付。两个分支均获准发布后，使用发布通知中的完整 Common 交付提交。Common 的原始基线固定为 `400fc152f1ff0164ab6de38778fabdb542f1e590`，它不同于本交付分支的提交。

## 1. 一键下载和配置

如果工作目录已有获准的原始 Common checkout，脚本会验证并复用。否则先通过批准的内网渠道取得 `kernel-k1-common-dependency-internal.tar.gz`。把压缩包原样放到 `$HOME/orderfile-kernel-k1/inputs/`，或使用 `--identity-archive` 指定已收到的路径。脚本自动校验、解包并准备 Common checkout，无需手工摆放三个源码文件。

GitHub Common 分支只携带三个源码文件、脚本及清单。原始 Git 提交和 tree 对象保存在单独的获准内网依赖包中。仅从公开分支下载的三个文件无法满足冻结 K1 的原始提交身份门禁。脚本缺少批准的原始 checkout 或身份包时会停止，保留原有配置。

```bash
set -euo pipefail
BASE="$HOME/orderfile-kernel-k1"
COMMON_DELIVERY_COMMIT='REPLACE_WITH_APPROVED_COMMON_DELIVERY_SHA'
mkdir -p "$BASE/inputs"
git -c credential.helper= clone --no-tags --single-branch --branch delivery/kernel-k1-common \
  https://github.com/lhmax2010/lld_optimization.git "$BASE/common-delivery"
git -C "$BASE/common-delivery" config remote.origin.pushurl /dev/null
test "$(git -C "$BASE/common-delivery" rev-parse HEAD)" = "$COMMON_DELIVERY_COMMIT"
"$BASE/common-delivery/Orderfile/kernel-k1-common/setup-k1-intranet.sh" \
  --common-commit "$COMMON_DELIVERY_COMMIT" --workspace "$BASE"
```

入口下载固定 K1，校验两个分支的文件清单及 SHA256，验证 Common 原始 Git 提交、Git 中的三个 blob 和工作区文件，并运行 12 项离线测试。首次运行生成 `handoff.json`。已有配置与文件保持原样。入口不启动 GBS。

## 2. 提供其他批准的内网输入并执行

打开 `$BASE/delivery/Orderfile/kernel-k1-intranet/README.md`，从“从批准的内网来源取得输入”开始准备 Kernel checkout、SRPM、SDK、发布配置、离线 RPM 快照、GBS 配置、工具与共享锁。Common 由上述脚本准备，跳过原指南中手工 clone Common 的命令。随后按原指南完成 preflight、四臂 Kernel 构建、双 TU 模块、Temporal Probe、独立核验和结果回收。

如果两个分支已有本地副本，只能通过 Git fetch、pull 或其他本地操作同步。更新后重新验证发行通知中的提交和 SHA256。内网端严禁 push、API 写入和上传构建输入或结果。
