# dso-diagnose

`dso-diagnose.py` 离线检查 ELF 包的实际链接参数和动态依赖。可单独复制脚本运行，依赖 Python 3.10+、GNU `readelf`（仅 ELF 模式）及可选的 `ldconfig`（只读 `-p -C`）。输出 JSON 到 stdout。输入为现存文件，工具全程只读，运行中仅调用宿主元数据读取程序。

## 检查链接顺序与默认参数继承

把编译驱动的 `-###` 回执中唯一一条实际 ld/LLD 命令，或以链接器为首元素的 JSON argv 数组，交给工具。链接日志需要覆盖产生目标 ELF 的最后一次链接。

```bash
python3 dso-diagnose.py --link-argv clang-trace.log --cwd /path/to/link-workdir \
  --initial-as-needed off --expect=--as-needed --expect=--gc-sections \
  --expect=-z,relro --expect=-z,max-page-size=4096
```

`library_inputs` 按展开后的链接顺序列出 `--as-needed`、`--no-as-needed`、`--push-state`、`--pop-state` 和静态搜索状态。已知链接器初态可用 `--initial-as-needed on/off` 注入，否则在首个明确状态之前显示 `null`。定向例外会出现在逐库列表。其他预期参数展示出现、缺失或被已建模的反向选项覆盖的情况。CI 应记录实际 argv 和初态来源，结合包级例外解释结果。

## 比较 ELF 和传递闭包

```bash
python3 dso-diagnose.py --root /path/to/extracted-rootfs \
  --elf /usr/lib/libpsl.so.5 --entry /usr/bin/curl \
  --candidate /path/to/candidate/libpsl.so.5.3.2
```

`--elf` 和可以重复指定的 `--entry` 使用镜像内绝对路径。默认以 `--elf` 本身为闭包起点。通过 `--candidate` 比较现有 ELF，通过 `--drop-needed libicuuc.so.78` 模拟单条直接边。两种模式都读取冻结的 Baseline rootfs，只有指定的 ELF 被替换或建模删边。可用重复的 `--library-dir` 指定有序的镜像目录，`--no-cache` 跳过 loader cache，`--readelf` 选择 GNU readelf 路径。

先读 `comparison`、`cache`、`owner_in_baseline`、`owner_in_candidate` 及未解边。然后检查退出闭包的路径、带初始化动态标签的对象、已删直接边上尚存的版本需求，以及强弱导入可能更换或失去的提供者。只在 A/B 中都存在的导入上作提供者比较，版本需求仍由单独字段报告。宿主缓存不可用时会标出 `unavailable`，缓存读取报错会使进程退出非零。

## 结果边界

| 输出 | 可能误判及复核方式 |
| --- | --- |
| 输入生效状态、默认参数缺失 | `-lfoo` 可能解析为 archive 或 linker script。`-l:foo.a` 和显式 archive 单独标出。工具按 GNU 响应文件常见的 POSIX 引号和链接工作目录展开，展开内容需和实际 argv 核对。库组、脚本、archive 抽取、LTO、链接器默认值和未建模的别名会改变结论。用实际 linker map、trace 和最终 `DT_NEEDED` 确认链接器行为。 |
| 闭包退出、未解边 | 使用单个 glibc 风格启动 namespace、RPATH/RUNPATH、`$ORIGIN`、简化的 `$LIB`、可用的 cache 和显式目录。宿主 cache 格式、目标 multiarch/HWCAPS、`$PLATFORM`、当前目录、`LD_LIBRARY_PATH`、secure-exec、解释器作用域和后续插件装载可改变可达性。应复制完整目标环境，用目标 loader trace 复核。 |
| 强弱提供者变化 | 近似使用同一作用域内的首个同名同版本动态导出。动态符号表中的导入可能没有实际执行的重定位或调用，未解析 weak 在 ELF 中有合法用途。版本回退、`LD_DYNAMIC_WEAK`、SELF/PROTECTED 绑定、interposition、IFUNC、audit、TLS、filter、`LD_PRELOAD` 及 `RTLD_GLOBAL/LOCAL/DEEPBIND` 会改变提供者或语义。新删导入、后加载消费者和 `dlsym` 字符串也可能漏报。用真实装载顺序、符号查找、重定位和功能回执验证。 |
| 初始化及动态查找线索 | 初始化标签可能来自 CRT。剩余对象的动态查找只按 `dlopen` 等导入名识别，间接调用、构造/析构副作用和插件生命周期需要运行时检查。版本锚点告警需要在目标 loader 下验证，尤其是同一 SONAME 仍可经其他边加载时。 |

JSON 差分用于审查优先级。退出码 0 表示成功生成报告。任何自动删边、修改可见性或发布决定仍需 ABI、业务语义和安全门禁。

## 回归检查

```bash
python3 -m unittest discover -s analysis/dso_diagnose -v
```

七个用例以 argv 和模拟 `readelf` 文本覆盖 flag 继承、响应文件、歧义与异常输入、镜像内绝对 symlink、保留导入的版本化 weak 提供者、替代依赖路径、版本锚点及未装载 owner。测试仅使用标准库和临时夹具。

现有 ARM libpsl A/B 的 [只读回放](../../experiments/dso_lightweight/evidence/libpsl/diagnostic-replay.json) 确认 ICU 参数状态 off→on、四个退出路径和六条 weak 导入换绑记录。回放中使用冻结 rootfs 中的其他文件并将 libpsl 替换为已保留的 A。实际 ARM loader 的 [A](../../experiments/dso_lightweight/evidence/libpsl/A/loader-list.out) 和 [B](../../experiments/dso_lightweight/evidence/libpsl/B/loader-list.out) 清单提供独立对照。
