# Tizen headed 镜像 ICF 检查

工具接受两张官方 headed ARMv7l 镜像和同目录的 SHA、包归属清单。可为每侧补充调试 RPM 和对应 Base 仓库。Python 3.10+ 与宿主 `llvm-readelf` 足够运行，`llvm-objdump` 可用于手工检查指令。XZ、gzip、bzip2 的 RPM 无需系统 RPM 工具。zstd RPM 需要 Python 3.14+。

## 1. 冻结两侧镜像和来源

从每侧已发布的 Unified `build.xml` 记录 Unified ID、`base_id` 和仓库地址。使用 `standard` 对应的 binary 和 debug 目录。为同一 headed profile 填写以下变量。每侧的 Base 必须来自本侧 `build.xml`。

```bash
set -euo pipefail
umask 077
TOOL="$PWD/tools/icf_image_check"
WORK=/path/to/private-scratch/icf-comparison
A_SNAPSHOT=https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_A
B_SNAPSHOT=https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_B
A_BASE=https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Toolchain/tizen-base-toolchain_BASE_A/repos/standard/packages/
B_BASE=https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Toolchain/tizen-base-toolchain_BASE_B/repos/standard/packages/
mkdir -p "$WORK"/{a,b,tmp}

get_arm() {
    local snapshot="$1" dest="$2" stem name
    stem="${snapshot##*/}_tizen-headed-armv7l"
    for name in build.xml         "images/standard/tizen-headed-armv7l/SHA256SUMS"         "images/standard/tizen-headed-armv7l/$stem.packages"         "images/standard/tizen-headed-armv7l/$stem.files"         "images/standard/tizen-headed-armv7l/$stem.tar.gz"; do
        curl --fail --silent --show-error "$snapshot/$name" -o "$dest/${name##*/}"
        printf '%s\t%s\n' "$snapshot/$name" "$(sha256sum "$dest/${name##*/}" | cut -d' ' -f1)"           >> "$dest/sources.tsv"
    done
    (cd "$dest" && sha256sum --check --ignore-missing SHA256SUMS)
    python3 -c 'import sys, xml.etree.ElementTree as e; print(e.parse(sys.argv[1]).findtext("base_id"))'         "$dest/build.xml"
}
get_arm "$A_SNAPSHOT" "$WORK/a"
get_arm "$B_SNAPSHOT" "$WORK/b"
# 核验两次打印的 base_id 与 A_BASE、B_BASE 一致后继续。
A_STEM="${A_SNAPSHOT##*/}_tizen-headed-armv7l"
B_STEM="${B_SNAPSHOT##*/}_tizen-headed-armv7l"
IMAGE_ARGS=(
    --a-image "$WORK/a/$A_STEM.tar.gz" --a-sums "$WORK/a/SHA256SUMS"
    --a-files "$WORK/a/$A_STEM.files" --a-packages "$WORK/a/$A_STEM.packages"
    --b-image "$WORK/b/$B_STEM.tar.gz" --b-sums "$WORK/b/SHA256SUMS"
    --b-files "$WORK/b/$B_STEM.files" --b-packages "$WORK/b/$B_STEM.packages"
    --scratch "$WORK/tmp"
)
```

镜像归档只读。工具匹配官方 SHA 后将根分区和 system-data 分区暂存到用户态临时目录。文件按路径配对，ELF 硬链接在各分区内按 inode 去重，保留字典序第一个路径。包归属解析遵循早期 P0 的镜像内目录链接规则。PT_LOAD 是 `p_filesz` 之和，其他体积均为静态字节。

## 2. 清单和所需调试 RPM

```bash
python3 -B "$TOOL/icf_image_check.py" "${IMAGE_ARGS[@]}" --output "$WORK/inventory"
for arm in a b; do
    snapshot="$A_SNAPSHOT"
    [[ "$arm" == b ]] && snapshot="$B_SNAPSHOT"
    python3 -B "$TOOL/fetch_debuginfo.py" \
        --pairs "$WORK/inventory/pairs.csv" --arm "$arm" \
        --snapshot "$snapshot/repos/standard/debug/" \
        --scratch "$WORK/$arm/debug" --manifest "$WORK/$arm/debuginfo-plan.json" --dry-run
done
```

检查两份计划的 `NOT_FOUND` 和 `AMBIGUOUS`。仓库文件清单按调试文件路径匹配，已知架构、NEVR 和 VCS 必须相符。对 Base 提供的 ELF，可把相应计划的 `--snapshot` 改为同侧 Base 的 debug 仓库。也可用可重复的 `--path /guest/path` 限定样本。检查后去掉 `--dry-run`，工具仅下载匹配的 RPM，核对 SHA 后放入该侧 `debug/rpms/`。用同一仓库 URL 追加下载可复用已核验缓存。不同快照可能有相同 NEVR/VCS 和路径，最终匹配须通过镜像 ELF 的 debuglink CRC，或在无 debuglink 时通过 build ID。

## 3. 合并和身份核验

```bash
python3 -B "$TOOL/icf_image_check.py" "${IMAGE_ARGS[@]}" --output "$WORK/audit" \
    --a-debug "$WORK/a/debug/rpms" --b-debug "$WORK/b/debug/rpms" \
    --a-base "$A_BASE" --b-base "$B_BASE"
```

- `pairs.csv` 记录两侧 SHA、包和版本、ELF 体积、各节及段的文件字节。
- `package-summary.csv` 和 `image-summary.json` 包含统计，后者另含调试覆盖和输入哈希。新增、删除与路径配对单列。配对路径的所属 RPM 有变化时，包级表将它记为原包删除、目标包新增。
- `folds.csv` 只比较两侧 `.text` 中同名且唯一的非零函数符号，记录 B 地址相同而 A 地址至少有两个的组。`ehabi-audit.csv` 用 A 的覆盖 unwind 描述做 12‑03 签名对比，B 的 survivor 类型供诊断。无法解析的组标为 `UNPARSEABLE`。签名保留原方法的内联描述字和 LSDA 异常规格索引，不覆盖全部 EHABI 格式，也无法证明运行时异常路径。
- `linker-identity.json` 记录每侧 Base repodata、两份 RPM 和 payload 哈希，以及 x86_64 LLVM RPM VCS。按 `probe-packed.py` 比较两个链接器的 `.text` SHA，允许整个 ELF 因 interpreter 等差异而不同。仓库不可用时该侧为 `BLOCKED`。该检查证明 Base 内发布的代码对应关系。需要实际下游链接器 argv 时另查构建日志。

## 4. 磁盘和发布

历史回归的两份压缩镜像约 **1.08 GiB**，待审计分区合计约 **2.61 GiB**。加上 LWE 调试文件、两侧 Base RPM 缓存及工作余量，此规模预留 **至少 8 GiB**。全量调试资料按两个 dry-run 的 RPM 大小，以及所选 RPM 中调试成员的未压缩体积另外预留。资料未盘点时先准备 **30 GiB**，大型 Chromium 等调试包按实测另加。分区和抽取的调试 ELF 在正常退出后清理，RPM 与报告保留在 scratch。

只提交允许公开的聚合统计、校验摘要和脚本。镜像、RPM、逐符号的 `folds.csv` 和 `ehabi-audit.csv`、完整路径级清单均留在私有工作目录。报告静态字节及审计覆盖，不能据此判定 PSS 或运行时正确性。
