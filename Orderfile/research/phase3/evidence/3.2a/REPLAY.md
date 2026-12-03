# Phase 3.2a 复验

运行需要 Python 3.11+、`qemu-arm-static`、GNU `readelf`、`rpm2cpio` 和 `cpio`。保留的 ARMv7l SDK 提供 Tizen Clang、LLVM、glibc/devel 和 libgcc。公开的 Compiler-RT RPM 用精确版本和摘要解包至独立资源目录。安装历史来源及公有 RPM 回执见 [Phase 2.3 根因报告](../../../phase2/ARM32_TEMPORAL_RUNTIME_GAP.md) 和 [Compiler-RT 1.6 回执](../../../phase2/evidence/2.3/compiler-rt-22.1.8-1.6.armv7l.receipt.txt)。

## 准备隔离目录

设置 `SDK_SOURCE` 为匹配的只读 SDK，`RUNTIME_RPM` 为保留的官方 `compiler-rt-22.1.8-1.6.armv7l.rpm`，在本目录运行以下命令。SDK 的软件包身份与关键输入哈希见 [运行结果](run/results.json) 和[总报告](../../PHASE3_2A_TEMPORAL_RUNTIME_REPORT.md)。

```bash
set -euo pipefail
: "${SDK_SOURCE:?Provide the retained Tizen ARMv7l SDK}"
: "${RUNTIME_RPM:?Provide the matching public Compiler-RT RPM}"
stage=$(mktemp -d)
mkdir -p "$stage/sysroot/usr/bin" "$stage/resource/lib/linux" "$stage/no-profile"
cp -R --reflink=auto --preserve=links,mode,timestamps \
  "$SDK_SOURCE/usr/"{include,lib,armv7l-tizen-linux-gnueabi} "$stage/sysroot/usr/"
ln -s usr/lib "$stage/sysroot/lib"
cp -L --preserve=mode,timestamps "$SDK_SOURCE/usr/bin/"{clang-22,llvm-profdata,lld} \
  "$stage/sysroot/usr/bin/"
ln -s lld "$stage/sysroot/usr/bin/ld.lld"
cp -R --reflink=auto "$stage/sysroot/usr/lib/clang/22/include" "$stage/resource/"
cp -R --reflink=auto "$stage/resource/include" "$stage/no-profile/"
printf '%s  %s\n' 1fa2a0fe88ddb5b7ddf48ee9e7d411532bebfef37836dc60e22919a011eb015f \
  "$RUNTIME_RPM" | sha256sum -c
rpm -K "$RUNTIME_RPM"
rpm2cpio "$RUNTIME_RPM" |
  cpio -i --quiet --to-stdout ./usr/lib/clang/22/lib/linux/libclang_rt.profile-arm.a \
  > "$stage/resource/lib/linux/libclang_rt.profile-arm.a"
chmod -R a-w "$stage/sysroot" "$stage/resource" "$stage/no-profile"
python3 replay.py --sysroot "$stage/sysroot" --resource "$stage/resource" \
  --without-profile "$stage/no-profile" --work "$stage/results"
```

`replay.py` 校验 archive、工具版本、编译与链接结果，模拟运行四个 Temporal 进程和一个普通 PGO 进程，再检查 profraw 的函数计数、首次访问顺序和 Build ID。它用 Clang 实际生成的 `-###` 链接 argv 驱动 ARM LLD。QEMU 的 guest CPU 型号为 `cortex-a15`，用于 ARMv7-A、Thumb-2、NEON/softfp 功能覆盖。每次运行应使用新的 `--work` 目录。

[命令记录](run/commands.jsonl)保留实参、工作目录、每次覆盖的环境变量及退出码，对本机路径使用占位符。`@SYSROOT@`、`@RESOURCE@`、`@WITHOUT_PROFILE@`、`@WORK@` 分别对应 staged sysroot、带 archive 的资源目录、无 archive 的资源目录和新输出路径。`@FIXTURE@`、`@QEMU@`、`@READELF@` 分别对应夹具源码和两项程序的实际路径。运行环境仅继承脚本显式构造的值。公开文本回执去掉了行尾空格。已归档五个小型原始 profile 和三个索引样本。ELF、对象和运行库保留摘要，其他索引重复结果的摘要见 [复验记录](run/reproducibility.json)。

在已生成的结果目录中，可以用以下命令复验动态加载的宿主文件路径。归档摘录移除了进程号和本机路径。 [加载证据](run/loader.opens.txt)

```bash
cd "$stage/results"
strace -f -qq -e trace=openat -o loader.openat \
  env -i LC_ALL=C PATH=/bin:/usr/bin TZ=UTC QEMU_SET_ENV=LD_TRACE_LOADED_OBJECTS=1 \
  /usr/bin/qemu-arm-static -cpu cortex-a15 -L "$stage/sysroot" ./temporal.elf
```
