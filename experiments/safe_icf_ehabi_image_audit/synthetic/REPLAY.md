# ARM EHABI / Safe ICF 最小复现

本复现只在宿主隔离目录内编译、链接和通过 QEMU 执行**合成程序**，未连接设备或执行镜像程序。`ehabi-fold-hidden.s` 中 `bad` 与 `good` 机器码和对 `callee` 的重定位相同；前者声明 CANTUNWIND，后者通过 `.save {lr}` 声明可展开。`throw-test.cpp` 使 `callee` 抛出 `int`，`main` 应跨 `good` 捕获该异常。

工具为既有 GBS 缓存 `clang-accel-x86_64-armv7l-0.4-1.1.armv7l.rpm` 提取的 Clang/LLD 22.1.8，SHA-256 分别为 `796d9c4650490199a50af32f3f1d56aa5e37f5516b6c6f959d4995dcd016325f`、`9ecd1893b14dd19d8ffb8b582e48c1a4f1019b45019e1851e227c55b9ba57405`；与 Phase 2A-R 的 native 工具哈希相同。目标 loader、libc、libstdc++、libgcc_s、libm 来自已下载 Baseline 1247737 rootfs，身份见 `runtime-results.json`。宿主 `/lib64/ld-linux-x86-64.so.2` 启动 native 工具；该工具缺少的 `libxml2.so.16` 在**隔离工具目录**中以宿主 `libxml2.so.2` 符号链接满足加载，未修改系统目录。此替代仅用于本次合成链接，必须视为复现环境的限制，不冒充 QuickBuild 原始链接环境。

在仓库根目录，先运行 `extract_inputs.py` 准备只读镜像副本，再从已缓存 RPM 解包工具到 `scratch/toolchain/`，并以 `debugfs -R "dump /usr/lib/<name> .../synthetic/sysroot/usr/lib/<name>"` 导出 `ld-linux.so.3`、`libc.so.6`、`libgcc_s.so.1`、`libstdc++.so.6.0.33`、`libm.so.6`。在 sysroot 内令 `libstdc++.so.6` 指向其完整版本。隔离的 native 工具目录中令 `libxml2.so.16` 指向宿主 `/lib/x86_64-linux-gnu/libxml2.so.2`。无需 chroot、系统安装或设备连接。

首先用 Clang 编译 `ehabi-fold-hidden.s`、`throw-test.cpp` 和 `start.s`。原始 Clang 生成的 `.llvm_addrsig` 将外部 `good` 调用目标标为地址显著，单靠该输入不会触发 Safe ICF。`omit_good_addrsig.py` 只把 `throw-test.o` 中 `good` 的一个 `.llvm_addrsig` 索引替换为已有索引的重复项，生成 `throw-test-nosig.o`；可执行代码、异常表、重定位和符号本身不变。它明确构造“该直接调用地址不需区分”的 Safe ICF 准入条件，与已有 LWE 内部函数折叠证据相符。这是合成元数据控制，不能当作真实组件编译器默认行为。

编译 argv（工作目录为仓库根目录，`ROOT=experiments/safe_icf_ehabi_image_audit`）：

```sh
CLANG="$ROOT/scratch/toolchain/emul/usr/bin/clang-22"
NATIVE_LIB="$ROOT/scratch/toolchain/emul/usr/lib64"
SYN="$ROOT/synthetic"
/lib64/ld-linux-x86-64.so.2 --library-path "$NATIVE_LIB" "$CLANG" -target armv7l-tizen-linux-gnueabi -march=armv7-a -mthumb -c "$SYN/ehabi-fold-hidden.s" -o "$SYN/ehabi-fold-hidden.o"
/lib64/ld-linux-x86-64.so.2 --library-path "$NATIVE_LIB" "$CLANG" -target armv7l-tizen-linux-gnueabi -march=armv7-a -mthumb -fexceptions -funwind-tables -fPIC -c "$SYN/throw-test.cpp" -o "$SYN/throw-test.o"
/lib64/ld-linux-x86-64.so.2 --library-path "$NATIVE_LIB" "$CLANG" -target armv7l-tizen-linux-gnueabi -march=armv7-a -mthumb -c "$SYN/start.s" -o "$SYN/start.o"
python3 "$SYN/omit_good_addrsig.py"
```

`none-nosig-link.log` 和 `safe-nosig-link.log` 保存完整最终 argv。两次链接输入相同，**唯一影响链接语义的参数差异为 `--icf=none` 与 `--icf=safe`**；输出文件和 map 路径各自独立。后者日志明确显示 `.text.good` 折入 `.text.bad`。前者 `good` 的 `.ARM.exidx` 为 `0x808400b0`（恢复 LR），后者 `good` 与 `bad` 同地址，剩余项为 CANTUNWIND。该变化不是地址重排，而是展开语义丢失。

执行 `python3 run_runtime.py` 时，对两个合成 ARM 程序各使用同一 QEMU、sysroot 和 10 秒限时，并禁止 core dump。结果在 `runtime-results.json`：`--icf=none` 退出 **0**，`--icf=safe` 因未捕获的 `int` 调用 terminate，QEMU 进程返回 **SIGABRT（Python exit_code -6）**。这证实该源码路径可造成真实异常传播失败；不证明现有 LWE 35 个差异组已在业务中触发该错误。

已保留源文件、`throw-test-nosig.o`、`ehabi-fold-hidden.o`、`start.o`、两个约 3.6 KiB 的结果 ELF、链接日志、映射文件和运行结果。重新从头执行需要既有 GBS RPM、两张镜像及目标 sysroot 库；本目录中的 `scratch/` 工具和库仅留 workspace，不发布第三方二进制。提出的 `proposed-lit/arm-icf-ehabi.s` 在当前 22.1.8 上应失败，待修复后作为 lit 回归测试。
