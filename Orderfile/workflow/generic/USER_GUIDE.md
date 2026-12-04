# Generic Orderfile Generation Core v1.1 · Phase 1

入口服务于一个任意命名的 x86_64 用户态 ELF DSO。调用方负责构建、场景、原始采集、TU 证据及功能 oracle。Core 负责读取真实 LLVM Temporal、统一生成、精确投影、LLD 重放和验证。

## 在本机运行原创双 TU 示例

使用 Ubuntu 24.04、Python 3.12、GNU binutils、常用构建工具及同一套 LLVM/LLD/compiler-rt 22.1.8。LLVM 安装方式沿用冻结指南。 [LLVM 安装](../standalone/USER_GUIDE.md#1-安装依赖及指定-llvm)

~~~bash
sudo apt update
sudo apt install --yes git build-essential python3 binutils
export LLVM_ROOT="$HOME/opt/llvm-22.1.8"
scope=Orderfile/workflow/generic
python3 -B "$scope/examples/run_demo.py" --llvm-dir "$LLVM_ROOT" --work-dir "$PWD/demo-run"
~~~

预期两个策略均显示 `6/6`、实际放置 6 个名次及 PASS。示例编译两个 TU，分别运行 east、west 两个带 Temporal 的进程。独立 held-out 调用两路并核对已知结果 `46 34`。两个策略分别演示 `profraw` 和已合并的真 `profdata`。运行目录须尚未创建。

下面的命令只更换组件命名和目录，沿用同一个 Core。

~~~bash
python3 -B "$scope/examples/run_demo.py" --llvm-dir "$LLVM_ROOT" --work-dir "$PWD/demo-renamed" \
  --dso-name survey-release.bin --source-root revised-source \
  --training-root obj/probe --release-root obj/deploy
~~~

## 接入自己的 Shared Library

1. Training 和 Release 使用同一源码 revision、目标 ABI 和可比编译配置，启用 `-ffunction-sections`。Training C/C++ 对象及 DSO 链接启用 `-fprofile-generate -ftemporal-profile`。建议使用 `-funique-internal-linkage-names` 保持局部符号身份可辨。两侧保留完整符号表、GNU Build ID 和 ET_REL。用 Clang `-MMD -MF <file.d> -MT <obj>` 保存每个对象的主源证据，记录编译 cwd 并选择两侧一致的逻辑 TU ID。
2. Training 链接保存实际 Map。Release 由 LLD 加 `--reproduce=<archive>` 保存单一链接闭包；按原 response 生成 reference ELF 和 Map，校验 ELF 与原 Release 逐字节一致。使用 `--no-demangle` 保留 Map 精确符号。示例的 `run_demo.py` 给出了实际调用。直接复算参考件时，到归档内的 `response.txt` 所在目录运行以下命令，`$REF_ELF` 和 `$REF_MAP` 使用工作区内的绝对输出路径。

~~~bash
"$LLVM_ROOT/bin/ld.lld" @response.txt --no-demangle -o "$REF_ELF" -Map "$REF_MAP"
readelf -n "$REF_ELF"
sha256sum "$REF_ELF" "$REF_MAP" "$RELEASE_CLOSURE"
~~~

3. 用真实负载运行 Training DSO。每个独立进程可用 `LLVM_PROFILE_FILE='profiles/run-N-%b-%p.profraw'` 区分。记录场景、轮次、进程引用及文件 SHA。用下列命令确认每份 profile 的唯一 Build ID 对应 Training ELF，且 trace 非空。Core 拒绝截断或缺失边界。

~~~bash
"$LLVM_ROOT/bin/llvm-profdata" show --binary-ids --temporal-profile-traces "$RAW"
readelf -n "$TRAINING_ELF"
sha256sum "$RAW"
~~~

4. 按模板填写输入，替换全部占位 SHA 和 Build ID。相对路径从 manifest 所在目录解析。每条 `map_label` 必须原样取自 Map 的对象名；此字段在 Release 还必须对应 LLD 归档根目录中的同一成员。`tu.source` 和 `tu.depfile` 带 SHA；依赖文件的第一条规则要明确记录对象和主 TU。带来源前缀的 IRPGO 名还要解析到该主文件。Core 检查已登记对象的源证据和两侧 TU ID／源文件 SHA。 [Manifest 模板](MANIFEST.example.json)

`profile.format=profraw` 接收有序原始文件列表，每份一条独立 trace。使用 `profdata` 时只提供一份真实 indexed 文件，并按原存储顺序为其中每条 trace 填写来源。元数据用于保留调用方的采集声明、轮次和上下文，二进制内容核验覆盖 Build ID、权重、边界与序列。已合并且没有真实来源记录的文件需要补齐采集回执。Google 只接受单位权重，固定 `size_map=None`。

~~~bash
export JOB="$PWD/orderfile-manifest.json"
export OUT="$PWD/generic-run"
python3 -B "$scope/core.py" generate --manifest "$JOB" --out "$OUT"
python3 -B "$scope/core.py" replay --manifest "$JOB" --out "$OUT"
python3 -B "$scope/core.py" verify --manifest "$JOB" --out "$OUT"
~~~

### 结果与失败恢复

| 路径 | 内容 |
| --- | --- |
| `generation/native.order` | 完整训练身份顺序。 |
| `generation/release.order` | 供 LLD 使用的精确 Release 符号。 |
| `generation/identity.tsv`、`coverage.json` | 排除类别、身份覆盖、已知训练代码字节并集覆盖。 |
| `generation/generation.json` | 策略、工具和 Core 哈希、Profile 来源、输出 SHA256 和 Generation ID。 |
| `replay/baseline/`、`replay/ordered/` | 两次链接的实际 ELF、Map；根目录有链接和布局回执。 |
| `rejection.json` | 身份门禁失败时的诊断，按阶段返回非零。 |

生成先处理整个训练身份序列，再执行 Release 投影。默认任何缺失都阻塞。调用方可明确允许缺独立范围的 `NO_TRAINING_OUTLINE` 或 `NO_RELEASE_OUTLINE`，并保留统计，消除原因仍待证。错误 TU、定位不明、同名多范围及共享地址歧义仍会阻塞。链接后从 ELF 与 Map 核对同一可执行输出节内的实物顺序，以及动态 ABI 和依赖签名。

切换策略或重新生成后须重放链接，即使名单字节相同。两个阶段在完整检查后原子发布。失败阶段保留的先前目录带旧 Generation 或 link attempt，`verify` 会拒绝。验证后的结果供调用方自己的功能测试消费。

## Phase 1 边界

单 DSO、Linux x86_64、LLVM 22.1.8、LLD ELF Map、能读取的无 ThinLTO ET_REL 和编译器 Make depfile 证据。Phase 1 依赖与真实基线等价的 LLD reproduction archive，不处理 ARM/Thumb、分开的 debug ELF、复合 archive 成员映射、多 DSO 聚合或完整 ABI/Unwind 分析。后续 EFL 接入先补 Meson/Ninja 的构建收据转换，多 DSO 再扩展 Build ID 分组，ARM 最后加入 Thumb 地址和 thunk 门禁。 [验证与计划](PHASE1_VALIDATION.md)

## 复算与旧入口的 FFmpeg 一致性

持有固定 v1.0 的完整本地工作目录时，可重新读取真实 Profile 并运行两个入口做字节级比较。脚本同时使用 FFmpeg 的实际动态库加载日志及留存 I420 输出哈希进行差分。没有留存原件时，可以按冻结指南构建和采集新的 v1.0 工作目录，再加 `--new-inputs` 以同一新 Profile 比较两个生成入口。工作目录都需要保留完整链接、编译及功能回执。

~~~bash
python3 -B "$scope/examples/compare_ffmpeg.py" --standalone-work "$STANDALONE_WORK" --out "$PWD/ffmpeg-parity"
python3 -B "$scope/test_core.py" -v
python3 -B "$scope/test_core.py" --demo "$PWD/demo-run" --other-demo "$PWD/demo-renamed" --out "$PWD/negative"
~~~
