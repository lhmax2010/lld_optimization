# 静态预修复检查命令

仅汇编、链接、读取 ELF；没有运行 ARM 程序。以下命令中的 `ROOT` 均为当前 workspace 内路径。实际工具二进制哈希、输入/输出哈希和返回结果见 `STATIC_RESULTS.json`。

```sh
ROOT=/home/linhao/lss/LLD_Optimization/experiments/ehabi_icf_fix
TOOL=/home/linhao/lss/LLD_Optimization/experiments/safe_icf_ehabi_image_audit/scratch/toolchain/emul/usr
HOST_LOADER=/lib64/ld-linux-x86-64.so.2
LIBS="$TOOL/lib64"

"$HOST_LOADER" --library-path "$LIBS" "$TOOL/bin/llvm-mc" -filetype=obj -triple=armv7a-none-linux-gnueabi "$ROOT/lit/arm-icf-ehabi-descriptors.s" -o "$ROOT/test-output/arm.o"
"$HOST_LOADER" --library-path "$LIBS" "$TOOL/bin/ld.lld" -shared --icf=safe --print-icf-sections "$ROOT/test-output/arm.o" -o "$ROOT/test-output/arm.so"
"$HOST_LOADER" --library-path "$LIBS" "$TOOL/bin/ld.lld" -shared --icf=none --no-merge-exidx-entries "$ROOT/test-output/arm.o" -o "$ROOT/test-output/none.so"
"$HOST_LOADER" --library-path "$LIBS" "$TOOL/bin/ld.lld" -shared --icf=safe --no-merge-exidx-entries "$ROOT/test-output/arm.o" -o "$ROOT/test-output/safe.so"
"$HOST_LOADER" --library-path "$LIBS" "$TOOL/bin/llvm-readelf" --relocations "$ROOT/test-output/arm.o"
"$HOST_LOADER" --library-path "$LIBS" "$TOOL/bin/llvm-readelf" --unwind "$ROOT/test-output/none.so"
"$HOST_LOADER" --library-path "$LIBS" "$TOOL/bin/llvm-readelf" --unwind "$ROOT/test-output/safe.so"

"$HOST_LOADER" --library-path "$LIBS" "$TOOL/bin/llvm-mc" -filetype=obj -triple=x86_64-unknown-linux-gnu "$ROOT/lit/icf-ehabi-non-arm.s" -o "$ROOT/test-output/x86.o"
"$HOST_LOADER" --library-path "$LIBS" "$TOOL/bin/ld.lld" -shared --icf=safe --print-icf-sections "$ROOT/test-output/x86.o" -o "$ROOT/test-output/x86.so"
```

标准 lit 中的 `FileCheck` 及修复版 LLD 均未运行；静态预修复结果不能当作 Patch 验证通过。
