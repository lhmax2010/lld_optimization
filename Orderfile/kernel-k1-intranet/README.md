# Kernel K1 内网 GBS 构建指南

本任务包验证 Tizen Linux 6.12.80 ARMv7l 的普通 C 函数重排、模块 `ld -r` 对照和 Temporal 插桩 ABI。全部 ARM32 构建由 GBS 执行。包内包含冻结 K1 补丁与夹具、接收方配置模板、构建入口、Common Adapter 和证据回收工具。设备、刷机、QEMU System、内核 Runtime 以及运行性能不在本次执行范围内。GBS 如需 ARM user-mode 仿真，请使用内网已批准的 GBS 环境。

## 1. 创建工作目录并校验任务包

分支发布后，内网端使用下列命令。接收侧 Git 操作限 clone、fetch、pull 和本地操作。禁止 Git push、API 写入及任何上传。不要为公开仓库配置写入凭据。

```bash
set -euo pipefail
BASE="$HOME/orderfile-kernel-k1"
mkdir -p "$BASE"/{inputs,results,gbs-roots}
git clone --single-branch --branch delivery/kernel-k1-intranet \
  https://github.com/lhmax2010/lld_optimization.git "$BASE/delivery"
git -C "$BASE/delivery" config remote.origin.pushurl /dev/null
git -C "$BASE/delivery" rev-parse HEAD
# 将上面输出与发行通知中的完整 Git commit SHA 核对。
cd "$BASE/delivery/Orderfile/kernel-k1-intranet"
sha256sum -c SHA256SUMS
diff -u FILE_WHITELIST.txt <(LC_ALL=C find . -type f -printf '%P\n' | LC_ALL=C sort)
python3 -B tests/offline.py
cp -n pins/handoff.example.json "$BASE/handoff.json"
chmod 600 "$BASE/handoff.json"
```

首次 clone 后，如需同步同一交付分支，使用以下命令并重新核对提交及清单。

```bash
git -C "$BASE/delivery" pull --ff-only origin delivery/kernel-k1-intranet
cd "$BASE/delivery/Orderfile/kernel-k1-intranet"
sha256sum -c SHA256SUMS
```

宿主机使用 Ubuntu 22.04.5 x86_64 与内网已安装的 GBS 2.0.1。检查以下实际依赖。由内网管理员提供 GBS worker 所需权限、ARMv7l 执行环境和宿主工具。所有入口用普通用户执行，GBS 所需权限沿用内网既有操作流程。

```bash
command -v bash python3 git gbs rpm rpm2cpio rpmspec cpio ar patch pgrep timeout sha256sum tar
gbs --version
gbs build --help
```

本地对照的真实 Kernel 构建使用了 `gbs -c … build -P tizen_unified_standard -A armv7l -B … --threads 1 --define '_smp_mflags -j4' --define '_toolchain_override clang'`。任务包使用 Common 已执行过的 `--include-all --style tar --disable-debuginfo --skip-conf-repos -R … -D …` 方式，在同一个 GBS 接口下提交独立的研究 spec 和锁定的离线依赖。内网预检读取本机 `--help` 并检查用到的参数。此处未实际启动 GBS 2.0.1 构建。

## 2. 从批准的内网来源取得输入

| 输入 | 固定身份与校验 |
|---|---|
| Kernel Git | Gerrit 项目 `platform/kernel/linux-rpi`，`refs/heads/accepted/tizen_unified`，锁定 `42aeefac58edeb081aff440f0b60be71cbe49755`。核对 Git HEAD 和十个关键文件。 |
| Kernel SRPM | `rpi4-linux-kernel-6.12.80-0.src.rpm`。SRPM 的 `linux-rpi.spec` 带同一 VCS commit。完整哈希见 `pins/BASELINES.json`，内部源码压缩包、spec、manifest 和 Patch0–8 的逐文件哈希见 `pins/SRPM_PAYLOAD.sha256`。 |
| ARM 发布配置 | 同一发布的 `arm-rpi4-linux-kernel-devel-6.12.80-0.armv7l.rpm` 内 `/boot/kernel/devel/kernel-devel-arm-rpi4/.config`。使用非 RT ARM 配置。SDK RPM 与配置各有独立哈希。 |
| LLVM | 实际 GBS guest Clang 和 LLD 必须为 22.1.8。上游源码基线及历史 Tizen 版本见 `pins/BASELINES.json`。审批后锁定 guest 的实际工具二进制和 RPM 依赖。 |
| Common | 接收方提供 `400fc152f1ff0164ab6de38778fabdb542f1e590` 的授权 checkout，含 `workflow/generic/provenance.py` 与 `workflow/vendor/validator/{elf,layout}.py`。程序校验 HEAD 和三个文件的字节。 |
| 研究输入 | K1 `8f88133e4e45fc74c71d8b8a3ded29ee77123d85` 与 Common Expansion `ce9e8a7915a2496adef0fd98c1a9d7f09078a339`。夹具、Kbuild 补丁、正反 Orderfile 和 Adapter 随包提供。 |

设定接收方批准的 `APPROVED_KERNEL_GIT` 和 `APPROVED_COMMON_GIT`，可指向本机现有仓库或批准的镜像。Kernel 镜像需包含固定 commit。两个候选即使都显示 Linux 6.12.80，也必须依据完整 commit 选择。以下命令在交付目录中创建独立 checkout，供 GBS 输入校验使用。

```bash
git clone --no-checkout "$APPROVED_KERNEL_GIT" "$BASE/inputs/kernel-git"
git -C "$BASE/inputs/kernel-git" checkout --detach 42aeefac58edeb081aff440f0b60be71cbe49755
git clone --no-checkout "$APPROVED_COMMON_GIT" "$BASE/inputs/common-git"
git -C "$BASE/inputs/common-git" checkout --detach 400fc152f1ff0164ab6de38778fabdb542f1e590
for tree in "$BASE/inputs/kernel-git" "$BASE/inputs/common-git"; do
  git -C "$tree" config remote.origin.pushurl /dev/null
done
```

从锁定 SDK RPM 提取配置。命令只读取 RPM，无需安装。模板中的 SDK RPM 路径可以与实际镜像布局一起调整。

```bash
set -o pipefail
SDK_RPM="$BASE/inputs/approved-offline-repo/RPMS/arm-rpi4-linux-kernel-devel-6.12.80-0.armv7l.rpm"
printf '%s  %s\n' bd074cebe72d5c92981933fa9c696d3cc388e4a4cb42eeddfcf1261c9c4df763 "$SDK_RPM" | sha256sum -c -
rpm2cpio "$SDK_RPM" | cpio --extract --to-stdout --quiet '*/kernel-devel-arm-rpi4/.config' > "$BASE/inputs/published-arm-rpi4.config"
printf '%s  %s\n' 688e66c3d0c2e31c09fb563d9905420475319787c4d6764cd7b7e210a4f6d33c \
  "$BASE/inputs/published-arm-rpi4.config" | sha256sum -c -
```

复制经批准的 `gbs.conf` 和匹配的 `build.conf` 到 `inputs/`。目标仓库应为已冻结的离线仓库，包含 `repodata/repomd.xml`、完整依赖及锁定 SDK RPM。所有文件均需列入清单，仓库在本次运行期间保持只读或不可变。文件路径中的空白会被配置校验拒绝，以兼容 GBS、RPM 宏和 Kbuild。

由内网维护者提供并核对离线仓库及 guest 锁。可按以下方式生成仓库快照清单，随后由输入所有者审核。清单保存在仓库目录外。不要利用失败构建的残留物更新批准清单以绕过门禁。

```bash
(
  cd "$BASE/inputs/approved-offline-repo"
  LC_ALL=C find . -type f -printf '%P\0' | LC_ALL=C sort -z | xargs -0 -r sha256sum --
) > "$BASE/inputs/OFFLINE_REPO.sha256"
sha256sum "$BASE/inputs/"{gbs.conf,build.conf,OFFLINE_REPO.sha256}
sha256sum "$(command -v gbs)"
```

请在内网管理的、与目标 buildconf/角色对应的批准 GBS worker 内取得依赖 RPM NVR 架构列表和实际工具 SHA。Kernel 与 SDK 模块/探针分别使用 `kernel-guest.json`、`module-guest.json`，格式见 `pins/guest-lock.example.json`。模块和探针使用相同的 BuildRequires。实际 guest 若与批准清单不符，脚本在首次目标编译前终止。跨机器的特定仓库快照、GBS 配置与 guest 安装清单由接收方锁定，当前手册没有预填未经验证的数据。

```bash
# 在批准的 GBS guest 中执行，与 handoff.json 的 guest_llvm 对应。
prefix=''  # LLVM=1 使用 guest PATH。采用绝对前缀时填写获准的 bin/ 路径。
LC_ALL=C rpm -qa --qf '%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}\n' | LC_ALL=C sort
for tool in clang ld.lld llvm-ar llvm-readelf; do
  sha256sum "$(command -v "${prefix}${tool}")"
done
"${prefix}clang" --version
"${prefix}ld.lld" --version
```

完成 `$BASE/handoff.json`。各 `path` 相对该 JSON 解析，也可用绝对路径。将配置、host GBS、依赖清单、两份 guest JSON 的实际 SHA256 填入。指定原有共享锁的实际文件，顺序为 heavy-stage 锁、GBS 锁。独占窗口使用 UTC ISO 格式，例如日期加 `T09:00:00Z`。按批准窗口设置 `gbs_timeout_seconds`。样例给 12 个 Kbuild jobs，历史 Kernel 命令为 4 个，可按共享主机调度调整。若配置 `guest_llvm` 绝对前缀，路径必须在锁定 guest 内并以 `/` 结束。任一 ARM32 阶段都在 GBS 内。Common checkout、离线镜像、工具及缓存均可放在不同磁盘。

`offline_repo` 是可独立配置的离线依赖缓存目录。GBS 通过 `-R` 读取这个固定快照，`-B` 另行绑定本次的 GBS Root。旧 worker 的可变缓存不参与本次构建。

## 3. 预检和四臂构建

采用新会话名。始终按原顺序非阻塞获取两个共享锁，检查无其他 GBS 作业，检查 I/O full avg60 ≤ 20、MemAvailable ≥ 10 GiB。Kernel 构建及结果所在文件系统均要求至少 80 GiB 可用。模块和探针门禁为 50 GiB。预检结果只代表该时刻，实际构建会重新检查。

```bash
cd "$BASE/delivery/Orderfile/kernel-k1-intranet"
CFG="$BASE/handoff.json"
RUN=k1-run01
./preflight.sh --config "$CFG" --session "$RUN"
./build-kernel.sh A0 --config "$CFG" --session "$RUN" --plan
./build-kernel.sh A0 --config "$CFG" --session "$RUN"
./build-kernel.sh A1 --config "$CFG" --session "$RUN"
```

`--plan` 会展开并校验 SRPM、生成 spec、解析 NVR、打印 GBS 参数后退出。临时演练路径在退出时清理。A0 使用发布配置与正常 Kbuild `zImage` 入口。A0 的 Kbuild 补丁关闭局部 function sections 与 Orderfile，只保留日志和 Map 采集。A1、AB、BA 使用同一 GBS worker 和同一绝对 Kbuild 对象目录。A1 开启 BCD TU 的 function sections。AB、BA 分别将 `_bcd2bin` 和 `_bin2bcd` 正反排序。完成 A1 入口即生成三个 arm。也可使用以下任一 arm 作为首次入口。矩阵已有成功回执时会重新验收并返回该 arm 路径。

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

构建和真实产物验收由内网运行后完成。历史构建数据和原始实验材料不随此分支分发。
