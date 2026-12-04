# 从零复现 FFmpeg libavcodec Orderfile · Standalone v1.0

本入口面向 Ubuntu 24.04 x86_64。它下载并核验 FFmpeg 8.0.1 上游源码，使用你指定的本机 LLVM 22.1.8。输入视频由本次构建的 FFmpeg 生成。Release 仅对 `libavcodec.so.62` 应用 Orderfile。两个产物使用同一份 LLD reproduction archive、相同链接参数和同一套依赖库。用于学习和验证布局的 FFmpeg 配置只启用所需的 MPEG-2、I420 和测试滤镜，默认用 C 路径，关闭 NASM 汇编、ICF 和 CDSort。

## 1. 安装依赖及指定 LLVM

从 Ubuntu 安装 C 构建环境和脚本工具。用普通用户执行其余步骤。工作目录及 LLVM 路径使用不带空格的常规 ASCII 目录名。

~~~bash
sudo apt update
sudo apt install --yes git build-essential binutils python3 pkg-config curl ca-certificates xz-utils
git clone https://github.com/lhmax2010/lld_optimization.git
cd lld_optimization
freeze_commit=$(git log -1 --format=%H --diff-filter=A -- Orderfile/workflow/standalone/FREEZE_OPEN_ISSUES.md)
test -n "$freeze_commit"
git checkout --detach "$freeze_commit"
~~~

准备一个带 `bin/clang`、`bin/ld.lld`、`bin/llvm-profdata`、`bin/llvm-ar`、`bin/llvm-nm`、`bin/llvm-ranlib` 和 Linux x86_64 compiler-rt profile runtime 的 LLVM 22.1.8 安装目录。已有指定工具链时，将 `LLVM_ROOT` 指向该目录。官方二进制包可按下列命令安装到用户目录，下载前为包及解压后的内容留出空间。 [LLVM 22.1.8 发布页](https://github.com/llvm/llvm-project/releases/tag/llvmorg-22.1.8)

~~~bash
export LLVM_ROOT="$HOME/opt/llvm-22.1.8"
mkdir -p "$LLVM_ROOT"
curl -fL -o LLVM-22.1.8-Linux-X64.tar.xz \
  https://github.com/llvm/llvm-project/releases/download/llvmorg-22.1.8/LLVM-22.1.8-Linux-X64.tar.xz
printf '%s  %s\n' df0e1ecf16caf3489a272a5eea4eec9b0d82878f6477fa309504f918a0006384 \
  LLVM-22.1.8-Linux-X64.tar.xz | sha256sum -c
tar -xJf LLVM-22.1.8-Linux-X64.tar.xz -C "$LLVM_ROOT" --strip-components=1
"$LLVM_ROOT/bin/clang" --version
"$LLVM_ROOT/bin/ld.lld" --version
"$LLVM_ROOT/bin/llvm-profdata" --version
~~~

预期三项工具版本均出现 `22.1.8`，SHA 检查输出 `OK`。若准备阶段报缺少 profile runtime，从同一 LLVM 构建安装对应的 compiler-rt，再使用新的工作目录。

## 2. 准备独立工作目录

~~~bash
export OF_WORK="$PWD/Orderfile/workflow/standalone/.local-run"
./Orderfile/workflow/standalone/workflow.sh prepare --work-dir "$OF_WORK" --llvm-dir "$LLVM_ROOT"
~~~

预期打印源码绝对路径、FFmpeg SHA256、LLVM target，以及用户工具与参考 SHA 的逐项 MATCH／DIFFERENT。源码位于 `source/ffmpeg-8.0.1/`，`workspace.json` 记录工具及 runtime 哈希。已有同一上游 tarball 时，可以加 `--source-tar /path/to/ffmpeg-8.0.1.tar.xz`，SHA 仍须通过。源码固定 SHA 来自本次验过上游发布签名的 tarball。 [FFmpeg 发布与签名说明](https://ffmpeg.org/download.html#releases)

## 3. Training Build 与视频生成

~~~bash
./Orderfile/workflow/standalone/workflow.sh build-training --work-dir "$OF_WORK" --jobs 6
./Orderfile/workflow/standalone/workflow.sh make-media --work-dir "$OF_WORK"
~~~

预期打印 Training `libavcodec.so.62` 的 GNU Build ID。该库的 C 对象启用 `-fprofile-generate -ftemporal-profile`。本次 FFmpeg 生成 24 帧和 18 帧的两段训练素材，以及 30 帧的留出素材。它们保存在 `media/`，宽高、帧数和 SHA 位于 `media/manifest.json`。媒体生成期间的 Profile 用临时目录隔离。

## 4. 真正采集与合并

~~~bash
./Orderfile/workflow/standalone/workflow.sh collect --work-dir "$OF_WORK"
./Orderfile/workflow/standalone/workflow.sh merge --work-dir "$OF_WORK"
~~~

训练的 `-threads 1` 控制 codec 线程，FFmpeg CLI 仍可能使用其他线程。预期 `profiles/raw/manifest.json` 记录两个独立解码进程及各自的原始文件 SHA。原始文件位于 `profiles/raw/by-build-id/<GNU Build ID>/`。`profiles/merged/libavcodec.profdata` 只合并 Training codec Build ID 的 raw 文件。每个进程有一条 Temporal trace，合并后检查顺序、权重及独立边界。

## 5. Release Build 与名单生成

~~~bash
./Orderfile/workflow/standalone/workflow.sh build-release --work-dir "$OF_WORK" --jobs 6
./Orderfile/workflow/standalone/workflow.sh generate --work-dir "$OF_WORK" --strategy llvm-bp
~~~

预期 Release 构建保存 `build/release/codec-repro.tar`，并在 `results/baseline/` 留下重放 ELF 和 Map。基线重放 ELF 应与原始 Release 构建字节一致。生成阶段打印两个名单的绝对路径、条数、SHA256、精确匹配率和排除计数。

| 路径 | 内容 |
| --- | --- |
| `orders/libavcodec.native.order` | 完整训练身份的生成器顺序；LLVM 模式包括原生源码注释。 |
| `orders/libavcodec.order` | 供 LLD 使用，每行一个已绑定的精确符号。 |
| `orders/identity.tsv` | 全量原始身份的采纳、排除原因及已核验 TU。 |
| `orders/manifest.json` | 策略、Profile／基线／名单 SHA256、匹配分母与排除计数。 |

身份检查结合两边的 ET_REL、真实 Link Map、最终 ELF 函数范围和构建依赖文件中的源 TU。有 IRPGO 前缀时，前缀也须对应同一 TU。`NO_TRAINING_OUTLINE` 或 `NO_RELEASE_OUTLINE` 表示缺少独立函数范围，原因仍待证实。`AMBIGUOUS_EXACT_SYMBOL`、`NO_OBJECT_MAP_TU_PROOF` 或 TU 不匹配的身份不进入 LLD 名单。

选用 Google Clustering 时，将 `--strategy llvm-bp` 改为 `--strategy google`。两条策略消费同一份真实 LLVM Temporal trace。Google 路线复用仓库内的 Chromium Clustering，保持独立序列、单位权重和 `size_map=None`。Generate 会更新固定输出文件，要保留两组结果可使用不同工作目录，或在切换前另行保存结果。

## 6. 重链接与功能验证

~~~bash
./Orderfile/workflow/standalone/workflow.sh relink --work-dir "$OF_WORK"
./Orderfile/workflow/standalone/workflow.sh verify --work-dir "$OF_WORK"
cat "$OF_WORK/results/summary.json"
~~~

预期 `results/orderfile/` 下出现 `libavcodec.so.62`、Map、LLD 日志、布局数据及 ABI 比较。LLD argv 新增 `--symbol-ordering-file=libavcodec.order`（名单按原字节复制到本次 LLD reproduction 根）；链接后通过 ELF 和 Map 核对名单排名。验证使用同一 Release `ffmpeg`，核实实际 codec 加载路径与 ELF 哈希，对两段训练视频和留出视频进行 I420 基线差分。通过时打印 `PASS` 和 72 帧。页数是相应链接实例中 205 个排名函数覆盖的静态虚拟页，受地址对齐影响。运行性能尚未测量。 [实测和边界](VALIDATION.md)

## 一键执行与恢复

在新的 `OF_WORK` 上执行以下入口，对应上述九个阶段。

~~~bash
./Orderfile/workflow/standalone/workflow.sh run --work-dir "$OF_WORK" --llvm-dir "$LLVM_ROOT" --jobs 6 --strategy llvm-bp
~~~

各子命令可独立执行。失败后查看 `logs/*.log`、候选的 `link.log` 或 Loader 日志，从失败阶段继续。已完成的 prepare/build/collect 会提示使用下一条显式命令。构建重试会保留失败工作目录为 `build/.*-incomplete-*`。重新采集或换工具链使用新目录。

切换或重新生成名单后，必须再次执行 `relink` 和 `verify`，即使名单字节相同。Relink 在 Linux 同一文件系统的临时目录中完成全部链接与布局/ABI 门禁，再原子发布。失败尝试可能保留上一份完整候选目录供追踪，当前验证会检查 Generation 和 link attempt，并拒绝历史候选。验证成功的 `results/summary.json` 写入策略、当前输入和输出的 SHA256；改动任一受管文件后重新走相关阶段。可用 `verify --strategy google` 显式指定预期策略。
