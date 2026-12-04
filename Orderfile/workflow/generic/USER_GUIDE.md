# Generic Orderfile Generation Core v1.1 · Phase 1

入口服务于一个任意命名的 x86_64 用户态 ELF DSO。正式输入使用 v2 Manifest。调用方负责构建、场景、原始采集、TU 证据及功能 oracle。Core 负责读取真实 LLVM Temporal、统一生成、精确投影、LLD 重放和验证。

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

3. 用真实负载运行 Training DSO，保留每次采集进程及原始文件。例如 `LLVM_PROFILE_FILE='profiles/run-N-%b-%p.profraw'`。直接采集示例在启动进程时记录 PID 与内核 start ticks，在进程退出后记录真实文件名、原始 SHA、Build ID、序列 SHA 及权重。结合 collection/run/scenario，这些字段组成逐进程 observation 及 collection 回执。既有外部输入用 `EXTERNAL_DECLARED`，附留存日志或采集清单的 SHA。该路径不会从文件名推测缺失的进程启动信息，也不能确认两个字节相同的文件来自独立采集。参见示例中的收据写法。 [Collection 模板](examples/COLLECTION.example.json)

~~~bash
"$LLVM_ROOT/bin/llvm-profdata" show --binary-ids --temporal-profile-traces "$RAW"
readelf -n "$TRAINING_ELF"
sha256sum "$RAW"
~~~

4. 按模板填写输入。相对路径从拥有引用的 manifest 或 collection 所在目录解析。每条 `map_label` 原样取自 Map，Release 标签也须对应 LLD 归档的同一成员。`tu.source` 和 `tu.depfile` 带 SHA；依赖文件第一条规则要明确记录对象和主 TU。带来源前缀的 IRPGO 名还要解析到该主文件。 [Manifest 模板](MANIFEST.example.json)

`profraw` 使用 collection 回执中的顺序。若使用 `profdata`，在 `profile` 增加 `indexed` 与 `index` 两个带 SHA 的 artifact。Index 记录实际 trace index、collection SHA、原始采集绑定、序列 SHA 和权重。Core 重新读取全部真实 raw，以固定参数重合并，并检查 indexed 的字节完全一致。原始文件或来源无法恢复的 indexed 输入需要补齐证据才能运行正式流程。调用方仍须确保采集证据真实，文件和 Build ID 不能单独认证发生过的物理进程。 [Index 模板](examples/INDEX.example.json)

需要验证缺独立定义时，安装 `pyelftools==0.32`，按需设置 `identity_proofs.training_root` 和 `release_root` 为原 DWARF 源路径根。Core 会结合 IRPGO、主 TU、inline origin、实例与调用者的 ET_REL／Map／ELF，逐条确定已证明的内联排除或可排序定义。无法证明的身份阻塞。只有明确匹配的冻结历史工作区才提供可选 `identity_proofs.reference` 比对实际重新计算的 DIE 和范围。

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
| `generation/generation.json` | 策略、Profile 来源、两次独立生成的 SHA256 和 Generation ID。 |
| `generation/dependency-lock.json`、`identity-proofs.json` | 公共阶段消费的完整本地依赖锁、逐身份正向证明。 |
| `active.json` | Generation 发布记录，`PUBLISHED` 时固定 Generation ID、完整回执和依赖锁的 SHA256。 |
| `replay/baseline/`、`replay/ordered/` | 两次链接的实际 ELF、Map；根目录有链接和布局回执。 |
| `rejection.json` | 身份门禁失败时的诊断，按阶段返回非零。 |

生成先处理整个训练身份序列，再执行 Release 投影。默认任何缺失都阻塞。v2 只接受逐身份正向证明。整类排除和仅凭缺少名字的排除均会阻塞。错误 TU、定位不明、同名多范围及共享地址歧义仍会阻塞。链接后从 ELF 与 Map 核对同一可执行输出节内的实物顺序，以及动态 ABI 和依赖签名。

切换策略或重新生成后须重放链接，即使名单字节相同。`generate` 先写入 `STARTED` 使旧 Generation 失效，完成目录发布后再原子写入 `PUBLISHED`。失败写入 `FAILED`，在两次发布之间中断保留 `STARTED`。`replay` 与 `verify` 都从原发布记录核对完整回执 SHA256。旧格式工作目录需要用原受管输入重新 `generate` 和 `replay`，可直接复用已保留且匹配的 Profile。验证后的结果供调用方自己的功能测试消费。

Google 使用冻结 upstream 和总排序适配器。等长 cluster 按内部符号序列字典序决胜，原有邻居权重、合并目标及 cluster 内部顺序沿用。BP 和 Google 均在独立进程重算。Dependency Lock 同时固定 Python、LLVM、LLD、实际 readelf、传递 reader 与受管输入。若工具或依赖内容或路径变化，按新锁重新生成及重放。Source/Map 路径和进程回执含本机信息，公开分享时仅发布脱敏回执。

## Phase 1 边界

单 DSO、Linux x86_64、LLVM 22.1.8、LLD ELF Map、能读取的无 ThinLTO ET_REL 和编译器 Make depfile 证据。Phase 1 依赖与真实基线等价的 LLD reproduction archive，不处理 ARM/Thumb、分开的 debug ELF、复合 archive 成员映射、多 DSO 聚合或完整 ABI/Unwind 分析。后续 EFL 接入先补 Meson/Ninja 的构建收据转换，多 DSO 再扩展 Build ID 分组，ARM 最后加入 Thumb 地址和 thunk 门禁。 [验证与计划](PHASE1_VALIDATION.md)

## 复算与旧入口的 FFmpeg 一致性

持有固定 v1.0 的完整本地工作目录并安装 pyelftools 时，可重新读取真实 Profile 并运行两个入口做字节级比较。脚本同时使用 FFmpeg 的实际动态库加载日志及留存 I420 输出哈希进行差分。没有留存原件时，可以按冻结指南构建和采集新的 v1.0 工作目录，再加 `--new-inputs` 以同一新 Profile 比较两个生成入口。工作目录都需要保留完整链接、编译及功能回执。

~~~bash
python3 -B "$scope/examples/compare_ffmpeg.py" --standalone-work "$STANDALONE_WORK" --out "$PWD/ffmpeg-parity"
python3 -B "$scope/test_core.py" -v
python3 -B "$scope/test_core.py" --demo "$PWD/demo-run" --other-demo "$PWD/demo-renamed" --out "$PWD/negative"
~~~


## P1 回归

下面的测试使用已生成的真实样例和保留资产。`test_p1.py` 的相同 raw 字节正例用 `setarch` 为两个测试进程关闭 ASLR，保留真实 PID/start ticks；其余测试沿用正常采集设置。

~~~bash
python3 -B "$scope/test_p1.py" --demo "$DEMO" --other "$RENAMED" --ffmpeg "$FFMPEG_PARITY" --out "$P1_TEST_OUTPUT"
python3 -B "$scope/test_determinism.py" --manifest "demo-google=$DEMO/google.json" --out "$DETERMINISM_OUTPUT"
python3 -B "$scope/test_publication.py" --manifest "$DEMO/google.json" --out "$PUBLICATION_TEST_OUTPUT"
python3 -B "$scope/test_training_inline.py" --llvm-dir "$LLVM_ROOT" --out "$TRAINING_INLINE_TEST_OUTPUT"
~~~

真实 Training-inline 样例需要 `pyelftools==0.32`，会编译两个小型 TU、采集两份真实 profraw 并运行两种策略和功能 oracle。各 `--out` 目录须尚未创建。 [独立复审整改记录](P1_REMEDIATION.md) · [最终定点整改](FINAL_P1_REMEDIATION.md)
