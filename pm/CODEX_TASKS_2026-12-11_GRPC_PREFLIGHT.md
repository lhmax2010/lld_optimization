# Codex 任务书：gRPC 动态符号表瘦身——离线预检（2026-12-11）

## 目的

全镜像 ELF 的动态符号表（`.dynsym` + `.dynstr`）共 64.1 MB，其中约 48.6 MB 的导出在镜像中没有直接使用者。gRPC 是其中最大的一个（约 3.9 MB）；它的 3 个库还导出了内嵌 abseil 的约 5,900 个符号（约 1.43 MB 代理值）。

下一步计划用 GBS 做 gRPC 的包级 A/B：Baseline 不改；Candidate 只多一个链接改动，用 version script 或 `--exclude-libs` 隐藏不该导出的符号。本任务是 GBS 之前的**离线预检**，要回答四个问题：
1. 改哪些库、用哪种机制；
2. 哪些符号必须保留；
3. 预计能省多少；
4. GBS 构建怎么做，值不值得做。

本任务**不做任何构建**，只读分析，产出 GBS 方案供 PM 和用户决定。

## 约束

- 不连接设备，不启动 GBS 或 QuickBuild，不提交 Gerrit 或上游，不向外部上传任何内容。
- 允许只读下载**公开**源码：gRPC 1.76.0 的上游 tag，以及公开可得的 Tizen 源码包或 spec。内部源码和内部仓库只能用本地已有的副本，不得外传。
- 不读写 Orderfile 项目的目录和锁；文件检索要限定在本项目目录和 NVMe 上的本项目 scratch 内。
- 公开仓库不写设备地址、内部主机路径、凭据或内部源码。可以提交：符号名列表、统计数字、脚本、spec 修改草稿。
- 静态估算必须标明是估算，不得写成实测收益。
- 门槛有歧义或者无法按字面执行时，按"门槛解释"规则处理：写明依据，按最接近意图的方式执行，并在报告中单列一节。
- 限时约 4 小时。完成后提交并推送。不修改 HQ 汇报、周报和矩阵。

## 步骤

### 1. gRPC 的组成

- 在 Baseline 1247737 rootfs（SHA 已核验）中，找出 gRPC 相关的所有包和 ELF，例如 `libgrpc`、`libgrpc_unsecure`、`libgrpc++` 系列、`libgrpc_authorization_provider`、`libgpr`、`libaddress_sorting`、`libupb*`，以及镜像中是否有独立的 `libabsl_*` 和 `libprotobuf`。
- 对每个 ELF 记录：
  - 包名和版本、SONAME、`DT_NEEDED`；
  - `.dynsym`、`.dynstr`、`.gnu.hash`、`.gnu.version*` 的字节数；
  - 导出符号数，按命名空间或前缀分类：gRPC 公开 C 接口 `grpc_*`、C++ `grpc::`、`absl::`、`upb_`、`google::protobuf::`、其他；
  - 符号版本（是否已有 version script）。
- 判断 abseil 是静态嵌入还是动态链接：看 `DT_NEEDED` 和符号来源，以及 spec/CMake 的 `gRPC_ABSL_PROVIDER` 等选项（如果能拿到 spec）。

### 2. 必须保留的符号

- 找出镜像中所有依赖 gRPC 库的 ELF，包括 `DT_NEEDED` 中直接列出的，以及通过同名符号可能绑定到 gRPC 的。
- 按动态链接的查找顺序，确定每个使用者的每个未定义符号实际会绑定到哪个库；得到每个 gRPC 库的**"被实际使用的导出集合"**。
- 对于同时由 gRPC 和其他库（例如独立的 `libabsl_*` 或 `libprotobuf`）提供的符号，标出绑定结果取决于加载顺序的情况，列为风险项。
- 动态查找的风险：在 gRPC 和它的使用者中，搜索 `dlopen`/`dlsym` 的使用，以及 `.rodata` 中与 gRPC 导出名相同的字符串，列出可能通过名字动态查找的符号。这只是启发式检查，结论写成"未发现"或"发现 N 处"，不写"不存在"。
- 公开接口：根据 gRPC 1.76.0 的公开头文件（`include/grpc/`、`include/grpcpp/`），列出应保留的公开 C/C++ 接口。如果某个公开符号目前没有使用者，仍然要保留。

### 3. 候选方案和预计收益

- 设计最小的改动机制，并说明选择理由：
  - **A：** 如果 abseil 以静态库方式链接，使用 `-Wl,--exclude-libs=<abseil 静态库>`；
  - **B：** version script，导出"公开接口 ∪ 被实际使用的导出集合"；
  - 也可以是 A 与 B 的组合。
- 为选定的方案生成：导出白名单文件、spec 修改草稿（只改链接参数，不改编译参数，不应用）、预期被隐藏的符号列表。
- 静态估算：只保留白名单中的符号时，各库 `.dynsym`、`.dynstr`、`.gnu.hash` 预计减少多少字节，ELF 合计预计减少多少。说明估算方法，例如字符串表的尾部合并会让实际收益小于估算。
- 说明预期的副作用：例如隐藏后 `-fvisibility` 级别的跨库内联与 ICF 可能变化，`.text` 也可能变小；这些只写方向，不估数字。

### 4. 源码和构建条件

- 确认本地是否已有 gRPC 的 Tizen 源码包、spec 和 GBS 构建条件（仓库快照、依赖）。缺什么列什么，以及能否从公开渠道获得。
- 估计构建规模：编译单元数，`-j1` 和 `-jN` 下的大致构建时间，内存和磁盘需求。给出建议：继续用 `--threads=1 -j1`，还是在 argv 审计仍然有效的前提下允许并行；也说明是否适合放到内网机器上构建。
- 写出 GBS A/B 的执行方案：Baseline 和 Candidate 各一次；单变量证明方法（编译 argv 全部相同，链接 argv 只多指定参数）；度量项（各节字节、ELF、RPM、导出集合）；ABI 检查（被实际使用的导出集合必须全部保留，公开接口必须全部保留）；QEMU 冒烟（最小的 gRPC 客户端/服务端调用，或者 gRPC 自带的简单测试程序）。

### 5. 结论

- 给出 GO / NO-GO 建议和理由。如果预计 ELF 合计减少不到 200 KB，或者存在无法排除的动态查找风险，要明确写出来。
- 列出需要 gRPC owner 确认的问题，例如：是否有插件或 SDK 用户通过 `dlsym` 使用内部符号，是否允许隐藏 abseil 符号。

## 输出

`experiments/grpc_dynsym_preflight_2026_12_11/`：
- `REPORT.md`；
- 各 ELF 的统计 CSV、使用者绑定 CSV、风险项 CSV；
- 导出白名单、spec 修改草稿（`.diff`，未应用）、GBS 执行方案；
- 末尾附 2–3 句可放进周报的进展描述，只写进展。

## 追加：GBS 阶段（用户已于 2026-12-11 确认在场，可以做 GBS 构建）

因为用户在场，预检和 GBS 合并执行。上面"本任务不做任何构建"的限制，由本节取代。

### G-0 开工前检查

- 确认本地有 gRPC 的 Tizen 源码包、spec、依赖仓库快照，以及 GBS 构建条件。缺任何一项就停止 GBS 部分，只完成预检，并在报告中列出缺什么。
- 资源门禁：NVMe 可用空间不少于 50 GiB，可用内存不少于 10 GiB。

### G-1 Baseline 构建（与预检第 1–3 步并行）

- 用原版 spec，不做任何改动，走与 GStreamer 相同的隔离 GBS 入口。保存 `execve` 追踪、构建日志和全部 RPM 的哈希。
- 并行度：在预检第 4 步的建议出来之前，先按 `--threads=1`；如果 `-j1` 下预计超过 6 小时，可以改用 `-jN`，前提是逐条的编译、链接 argv 审计仍然可行；同一 N 必须用于 Candidate，并写进报告。
- 认证：隔离入口需要管理员权限时，提示用户在终端输入密码。不得绕过或修改隔离方式，不保存、不记录密码。

### G-2 Candidate 的放行条件（全部满足才构建，否则停在 Baseline，回报等 PM 决定）

1. 改动机制已经确定（A、B 或 A+B），并且只改链接参数，不改编译参数。
2. 白名单覆盖了"被实际使用的导出集合"和公开接口，两者都要 100%。
3. 动态查找检查中，没有发现涉及"将被隐藏的符号"的 `dlsym` 或同名字符串；如果有，列出后停止。
4. 静态估算的 ELF 合计减少不少于 200 KB。

### G-3 Candidate 构建与验证

- 与 Baseline 相比只差 spec 中的这一处链接改动：依赖 NEVR 与 Baseline 完全一致，并行度相同，源码和其余文件逐字节相同。
- 单变量证明：编译 argv 全部相同；链接 argv 只多出指定参数，且只出现在目标库的链接命令中。
- 度量：各 ELF 的 `.dynsym`、`.dynstr`、`.gnu.hash`、`.gnu.version*`、`.text`、PT_LOAD，以及 ELF 合计；全部 RPM 的压缩后字节，运行时 RPM 和 debuginfo 分开统计；与静态估算对比。
- ABI 检查：
  - "被实际使用的导出集合"必须 100% 保留；
  - 公开接口必须 100% 保留；
  - 其余导出的变化逐项列出；
  - SONAME、`DT_NEEDED`（集合和顺序）、符号版本、安全标志都不变；
  - RPM 的 Provides/Requires 不变。
- 使用者检查：对镜像中每个依赖 gRPC 的 ELF，用 Candidate 的库重新做一次符号解析，所有未定义符号都必须能解析到。
- QEMU 冒烟：用隔离的 `qemu-arm` 和保存的目标 loader/libc，运行最小的 gRPC 调用（gRPC 自带的简单测试程序，或者自写的回环客户端/服务端）。两边的输出必须一致。
- 停止规则：编译或链接失败记为 FAIL，保留日志后停止，不调整其他参数；环境类错误允许修复后重试 1 次。

### 输出

在同一目录追加 `GBS_AB.md`，给出 Baseline 和 Candidate 的对比、ABI 和使用者检查、QEMU 结果和结论。每完成一个阶段就提交并推送一次。

## PM 决定（2026-12-11，预检之后）：G-0、G-2 门槛的修订，进入 GBS 第二轮

预检结论已采信（`cb408d6`）。下面两处阻塞由 PM 作出决定，作为研究实验的门槛定义：

### D-1 源码和依赖（修订 G-0）

- A/B 实验比较的是 Baseline 与 Candidate 两次构建，不要求与镜像中的那一版逐字节相同。**批准使用公开 SRPM `grpc-1.76.0-0.src.rpm`（Unified `20261203.225642` 快照）** 作为两边共同的源码输入；它的 NEVR 与镜像中的 `libgrpc 1.76.0-0` 相同。
- 构建环境使用保存的 GBS 配置（Base `20261203.022926` / Unified `20261203.094314`）。依赖由 GBS 解析，**不要求事先核齐 158 项**；构建完成后证明 Baseline 与 Candidate 的依赖 NEVR 完全一致即可。若依赖无法解析，记为 BLOCKED 并回报缺失的包。
- 构建完成后，比较 Baseline 的 23 个 ELF 与镜像中对应 ELF 的导出集合，报告差异规模（例如导出名的增减数）。这一项只用于说明代表性，不作为门槛。

### D-2 "必须保留"的定义（修订 G-2 第 2 条）

白名单 = 以下三类的并集，其余导出全部隐藏：
1. **公开命名空间与前缀**（按 demangle 后的名字判断）：
   - `grpc::`（含 `grpc::internal`、`grpc::experimental`）、`grpc_event_engine::`；
   - C 接口 `grpc_*`、`gpr_*`、`census*`、`upb_*`、`_upb_*`、`address_sorting_*`；
   - 上述命名空间中类的 vtable、typeinfo、typeinfo name、guard 变量和 thunk。
2. **镜像中实际使用的符号**：任何 ELF 的未定义符号，只要按模型会绑定到这 23 个库就保留，包括 23 个库彼此之间的引用。
3. 预检中 1,049 行绑定记录涉及的全部名字。

另外：
- 13 个"仅有同名符号"的潜在使用者，凡是不在 `DT_NEEDED` 中依赖当前 gRPC SONAME、并且自带旧版 gRPC 副本的，不在本次范围内，在报告中逐一列明。
- 与独立 abseil/protobuf 库重名的 99 个符号：隐藏 gRPC 中的副本是允许的，因为 gRPC 内部会绑定自己的副本，外部使用者则会绑定独立库中的定义。报告中说明这是一项行为变化。
- 对外 SDK 用户的接口约定交给 gRPC owner 确认，**不阻塞本次研究测量**。

### D-3 机制和作用范围

- 使用一个匿名 version script，格式为 `{ global: <白名单>; local: *; };`，通过 spec 的 `LDFLAGS` 统一传入。
- 由于 LLD 默认会把"白名单中不存在的名字"当作错误，允许同时加 `-Wl,--undefined-version`。这两个参数合起来算作**一个链接改动**。
- 编译参数不变。
- 构建后用 argv 审计说明这两个参数实际作用到了哪些链接目标（23 个库和各个可执行文件）。可执行文件本来就不导出符号，所以不受影响，这一点也要验证。

### D-4 Candidate 放行（替代原 G-2）

按 D-2 生成白名单后，重新估算节省量：
- 估算的 `.dynsym` + `.gnu.hash` 减少量不少于 200 KB，才构建 Candidate；
- 动态查找检查仍然要求"未发现"涉及被隐藏名字的 `dlsym` 或同名字符串。

### D-5 Candidate 的额外验证（追加到 G-3）

1. **解析检查：** 对这 23 个库自身，以及镜像中依赖它们的 ELF，用 Candidate 的库重做符号解析，未定义符号必须 100% 能解析到。
2. **公开接口实测：**
   - 用 Candidate 构建产出的 `protoc` 和 `grpc_cpp_plugin`，加上 gRPC 上游 `examples/protos/helloworld.proto`，生成代码；
   - 写一个使用 `grpc::CreateChannel`、`ServerBuilder`、同步 stub 的回环客户端/服务端；
   - 分别链接到 Baseline 和 Candidate 的库，必须都能成功链接，并在 QEMU 中完成一次回环调用，两边输出一致。
   - 如果 GBS 构建中没有产出可以在主机上运行的 `protoc` 和 `grpc_cpp_plugin`，可以用同版本的公开工具在主机上生成代码，并在报告中说明。

### D-6 补齐依赖（PM 决定，2026-12-11，针对 `8bf9476` 的 BLOCKED）

缺少的 8 项依赖属于环境问题：保存的本地仓库只覆盖了 GStreamer 构建所需的包。批准按以下方式补齐，补齐后从 Baseline 重新开始：

1. 从 Tizen 公开下载站（download.tizen.org）的**同一快照**，即 Base `20261203.022926` 和 Unified `20261203.094314`，只读下载 8 个缺失 provider 对应的包及其全部传递依赖，补进本地仓库（或者把这两个公开快照仓库加为 GBS 的远程仓库，二选一，在报告中说明）。
2. 如果这两个快照在公开站上已经不存在：整体改用与 SRPM 同源的 Unified `20261203.225642` 快照，以及对应的 Base 快照。此时 GStreamer 的保存环境不得改动，另建一个 gRPC 专用的构建根。
3. 记录每个新增包的 NEVR、来源 URL 和 SHA-256。Baseline 和 Candidate 必须使用补齐后的同一个仓库，构建后证明两边依赖 NEVR 完全一致。
4. 不得修改 spec 来规避依赖，例如关闭 Python 绑定；原版 spec 保持不变。
5. 下载只允许读取公开站点，不上传任何内容。补齐后仍有依赖无法解析时，记为 BLOCKED，列出包名后停止。

### D-7 改用当前可用的公开快照对（PM 决定，2026-12-11，针对 `1f6f6db` 的 BLOCKED）

背景：镜像对应的 Unified `20261203.094314`，以及备用 Unified `20261203.225642` 配套的 Base `20261130.045135`，在公开站上都已返回 404。A/B 实验只要求两边环境相同，因此批准如下做法：

1. 在 download.tizen.org 上找出**当前仍然可以访问的最新一对**快照：一个 Unified 快照，加上它的 `build.xml` 中指定的那个 Base 快照，两者都必须能访问。只能使用这一对，不得混用其他快照。
2. 另建一个 gRPC 专用的构建根和本地仓库缓存，不得改动 GStreamer 的保存环境。记录两个快照的 ID、`build.xml` 的 SHA，以及实际用到的每个包的 NEVR、来源 URL 和 SHA-256。
3. 源码使用**同一个** Unified 快照中的 gRPC SRPM。
   - 版本仍是 1.76.0：沿用 5,808 个符号的白名单；
   - 版本不同：按 D-2 的规则，用新 Baseline 的导出重新生成白名单（镜像中的使用者集合不变），并报告新旧版本在导出集合上的差异。
4. 工具链核对：构建实际执行的编译器必须是 Clang、链接器必须是 LLD，记录版本和 SHA。若使用 GNU ld，记为 BLOCKED 后停止。Clang/LLD 版本与 22.1.8 不同时继续，但要在报告中写明。
5. Baseline 与 Candidate 都在这个构建根中完成，构建后证明两边依赖 NEVR 完全一致。原版 spec 不改。
6. 如果找不到满足第 1 条的快照对，或者补齐后仍有依赖无法解析，记为 BLOCKED，并给出"改到内网机器构建"所需的输入清单：SRPM、spec、白名单、Candidate 的 spec diff、验证脚本、需要带回的脱敏结果格式。不要再尝试其他公开快照组合。

### D-8 工具链覆盖与认证恢复（2026-12-11）

- 公开构建日志显示本快照 gRPC 原本由 GNU 14.2.0 编译。允许 Baseline 与 Candidate 两边都使用同一个 gRPC 专用构建入口中的 `_toolchain_override clang` 宏；这一项不算 A/B 变量，但要在 GBS_AB.md 中写明 Baseline 已不是公开原版构建。
- 是否真的用了 Clang + LLD，只以实际 execve/argv 记录为准。链接器若是 GNU ld，按 D-7 记为 BLOCKED。
- Baseline 与镜像 23 个 ELF 的导出差异照常报告。如果差异超过 1%（按导出符号数计），Candidate 照样构建，但收益只能写成"Clang 构建下"的结果，不能直接换算到镜像。
- 认证：由用户在终端重新输入密码后，从未改动的 Baseline 入口继续。快照对、SRPM、白名单都已冻结，不重新选择。

### D-9 工具链来源（2026-12-11，回应 e98371b）

背景：公开站上 20261210.120633 / 20261205.142324 这对快照的项目配置要求 gcc/gcc-c++，构建实际用的是 GCC 14.2.0 + GNU ld 2.43；`_toolchain_override clang` 没有任何作用。而之前 20261203 那对快照的公开 gRPC 构建日志显示用的是 Clang；GStreamer 的保存环境实测是 Clang 22.1.8 + LLD 22.1.8。做 A/B 的目的，是测量**和镜像一致的工具链**下的效果。

1. **先确认镜像用的是什么工具链（离线，只读）。** 读取镜像中 23 个 gRPC ELF 的 `.comment` 节，以及能说明链接器身份的信息（LLD 会写入 `Linker: LLD x.y.z`），写进 GBS_AB.md。
   - 23 个都是 Clang + LLD：走第 2 条。
   - 23 个都是 GCC + GNU ld：D-7 里 LLD 的要求作废（那条是按"镜像由 LLD 链接"写的）。直接用 D-8 的 GCC 构建根做 Baseline 和 Candidate，结论标注"GCC/GNU ld，与镜像一致"。
   - 两者混杂或无法判断：BLOCKED，报告具体情况。
2. **移植工具链配置（两边同样处理）。** 把 GStreamer 保存环境（20261203 那对快照）的项目配置和 D-8 下载的项目配置（SHA `94dc8d3e…`）做 diff。只把与编译器、链接器选择有关的部分移植到 gRPC 专用根的本地项目配置里：Required/Preinstall/Substitute 中的 gcc → clang/lld 替换、选择 CC/CXX 和 `-fuse-ld=lld` 的宏、对应的 optflags 差异。其他内容不动。
   - 把完整 diff 和移植后的配置 SHA 写进 GBS_AB.md，并逐行说明为什么要移植这一行。
   - 所需的 clang、lld、compiler-rt 等包只能来自所选 Base/Unified 快照（Base 元数据中有 Clang 22.1.8-9.4）。不得从 20261203 的缓存中取包。
   - 以 execve 为准核对：编译器必须是 Clang，最终链接器必须是 LLD。记录可执行文件的 SHA，并与 GStreamer 环境的 Clang `a4503090…` 和 LLD `16ca0f9b…` 比较；不同时写明差异，不算失败。
   - 这一项算"环境修复"，最多尝试 1 次。移植后仍不是 Clang + LLD，或者需要的改动超出工具链选择的范围（例如要换掉大量其他包），记为 BLOCKED，并按 D-7 第 6 条写出改到内网机器构建的输入清单。
3. 其余流程不变（Baseline → 与镜像的导出差异 → Candidate → G-3/D-5 验证）。导出差异超过 1% 时，按 D-8 标注。

### D-10 链接器身份已有证据；改用 Toolchain 项目快照（2026-12-11，回应 d1aabb5）

**PM 更正。** 镜像检查库 `/home/linhao/lss/LLD_Image_Check` 的 `TARGET-LINKER-EVIDENCE.tsv` 已按 METHODS.md 第 2 节（用 debuglink CRC 与 debuginfo 配对，读取其中的链接器标记）记录了 gRPC 的链接器身份。D-9 的 23 个镜像 ELF 按 SHA-256 与该表逐个对上（23/23），对应的都是：

- 快照：公开 RBS 项目 `tizen-unified-toolchain_20261209.132643`
- 包：`libgrpc-0:1.76.0-0.armv7l`
- 链接器标记：`Linker: LLD 22.1.8`
- 编译器：UNKNOWN（发布物中同时有 Clang 和 GCC 的 ident，不能证明前端）

D-7 选错了项目：`/snapshots/TIZEN/Tizen/Tizen-Unified` 是 GCC 项目，而 LLVM/LLD 产物来自 `https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/` 及其配套的 `tizen-base-toolchain`。D-7 中的快照选择和 D-9 第 2 条（移植配置）作废；D-8 的 GCC 构建根只作历史记录，不再使用。

1. **独立复核链接器和编译器身份（离线，只能用公开下载）。** 从 `tizen-unified-toolchain_20261209.132643` 的 debug 仓库下载 `libgrpc-debuginfo-1.76.0-0.armv7l.rpm`，按 debuglink CRC32 与 23 个 ELF 配对，读取：
   - `.comment` 中的链接器标记；
   - gRPC 自身编译单元的 `DW_AT_producer`，用来判定编译器。

   23/23 都是 LLD，链接器门槛就算 PASS。编译器按 `DW_AT_producer` 判定，写进 GBS_AB.md。如果 gRPC 编译单元里有 GNU 的 producer，报告具体比例后停止。
2. **构建环境改用 Toolchain 项目的快照对。** 首选 `tizen-unified-toolchain_20261209.132643`，Base 用它的 build.xml 指定的 `tizen-base-toolchain` 快照，两者都要能访问；不能访问时，改用当前能访问的最新一对 Toolchain 快照，并说明原因。不混用其他快照，也不改项目配置，用它原生的 Clang/LLD 选择。另建 gRPC 专用根，不动 GStreamer 环境和 D-8 的构建根。记录快照 ID、build.xml 的 SHA，以及每个已安装包的 NEVR、URL 和 SHA。
3. **源码**用同一 Toolchain 快照里的 gRPC SRPM。如果它与已检查的 SRPM（SHA `3c409c07…`）字节相同，就沿用 5,808 个符号的白名单；不同则按 D-2 重新生成，并报告差异。
4. **execve 门槛照旧**：编译器必须是 Clang，最终链接器必须是 LLD。记录可执行文件的 SHA，并与 GStreamer 环境的 `a4503090…` 和 `16ca0f9b…` 比较。
5. **Baseline 额外核对**：把 Baseline 中 23 个 ELF 的 SHA 与镜像比较。逐字节一致最好，作为可重现性的证据；不一致时，报告 `.dynsym`、`.gnu.hash`、`.text` 等主要节的大小差异和导出集合差异（超过 1% 时按 D-8 标注）。然后按原流程进行 Candidate 构建和 G-3/D-5 的全部验证。
6. Toolchain 快照对也不可用，或依赖无法解析时：记为 BLOCKED，按 D-7 第 6 条写出改到内网构建的输入清单，不再尝试其他组合。

### D-11 白名单补上包内构建期使用者，Candidate 重建一次（2026-12-11，回应 fcec693）

**审核结论。** D-10 的 Baseline 与镜像中的 23 个 ELF 逐字节一致（23/23），工具链实测是 Clang 22.1.8 + LLD 22.1.8，GNU ld 调用为 0。这是很强的可重现证据，Baseline 不需要重建。

Candidate 链接 `grpc_cpp_plugin` 时失败。原因是 PM 在 D-2 定的白名单范围漏了两类：
- 包内构建期的使用者，例如各个 `grpc_*_plugin`；
- 不在镜像里的包内库，例如 `libgrpc_plugin_support.so`（属于 grpc-devel）。

全局 LDFLAGS 让 version script 作用到了包里的每一次链接。这是 PM 的规格错误，不是执行问题。

1. **白名单按机械规则补充**（门槛不变）：
   a. 包内构建出的、不属于镜像 23 个 ELF 的共享库（如 `libgrpc_plugin_support.so`）：把它在 Baseline 中的全部动态导出都加入白名单，即不裁剪这些库。
   b. Baseline 构建中**每一个 LLD 链接产物**，包括没有打包的中间工具和测试程序，按 execve 记录取全部 45 次链接的输出：凡是由包内库提供的未定义符号，全部加入白名单。
   c. 原有的规则（D-2 的公开命名空间、镜像使用者、1,049 条绑定）保持不变。
   d. 报告新增了多少名字、按来源分别多少，以及新的静态估算。估算低于 200 KB 时，按 D-4 停止。
2. **重建前先做离线预检**（必须 PASS）：
   - 用新的 map 对 Baseline 的 45 个链接产物和镜像的 37 个使用者 ELF 做静态解析模拟：每个由包内库提供的未定义符号都必须在 map 中；
   - 写成一个脚本一次跑完，输出 PASS/FAIL 表；
   - 有任何 FAIL 就停止，不构建。
3. **Candidate 只重建 1 次**：spec diff 与 D-10 相同，只换 map 文件；继续使用同一构建根和同一快照对，不重建 Baseline。再次链接失败就记为 FAIL 并停止，不再改白名单。
4. 构建成功后，按 G-3/D-5 完成全部验证：
   - 单变量 argv 审计和参数作用范围；
   - 依赖 NEVR 一致；
   - 各节、ELF、RPM 的大小对比；
   - ABI；
   - 23 个库自身，以及镜像中依赖它们的 ELF，未定义符号 100% 能解析；
   - helloworld 回环在 QEMU 中跑通。
5. 遵守 `pm/CODEX_TOKEN_RULES.md`：等待构建用阻塞命令；日志只读摘要；最终回报不超过 15 行。

### D-12 保留多处定义的符号、修复 QEMU 环境，Candidate 再建一次（2026-12-11，回应 b3c9911）

**审核结论（PM 已对照 CSV 复算）。** 23 个 ELF 合计 24,201,620 → 13,742,824 B（−10,458,796 B，−43.2%）。其中：
- `.dynstr` −7,118,435 B；
- `.dynsym` + `.gnu.hash` −1,083,396 B；
- `.text` −749,020 B、`.rodata` −493,475 B，来自导出被隐藏后 gc-sections 回收的代码；
- 运行时 RPM −1,858,424 B（−36.0%）。

体积效果远超 D-4 的估算，原因是 PM 的代理指标漏掉了 `.dynstr` 和代码回收。

但 Candidate 多出 5 条"指标重复注册"诊断，Baseline 为 0。这说明隐藏符号改变了运行行为：原来多个 DSO 中同名定义的全局对象，靠符号抢占（interposition）统一成一份；隐藏后变成每个库各有一份。PM 在 D-2 允许隐藏碰撞符号，没有考虑包内多个库之间的同名定义，这是 PM 的规格错误。修正之前，这个方案不能算有效。

QEMU 两边都在 `libabsl_time` 的同一条指令（`strexd`）上 SIGILL，qemu-arm 是 5.2.0。这判定为环境问题（INCONCLUSIVE），不归因于 Candidate。

1. **离线诊断（不构建）。** 从 D-11 Candidate 的 QEMU 日志中列出 5 个重复注册的指标名。找到注册它们的代码，以及进程里实际加载的、含该代码的库，指出是哪些被隐藏的符号导致出现多份。一个脚本完成，写成表。
2. **白名单新规则 D-12：** Baseline 中，凡是同一个名字在包内 2 个及以上 DSO（23 个运行时库加上 `libgrpc_plugin_support`）中都作为动态导出定义的，全部保留为 global，以保持原来的抢占语义。其余规则（D-2、D-11）不变。
   - 报告新增名字数，并按类型（对象、函数、TLS、guard 变量、vtable/typeinfo 等）分类。
   - 新的静态估算这次必须把 `.dynstr` 计入。估算低于 200 KB 时停止。
3. **预检**：D-11 的 82 行全部要过，另加一行"多处定义的符号 100% 保留"。全部 PASS 才构建。
4. **Candidate 只重建 1 次**，只换 map 文件，沿用 D-10/D-11 的构建根，不重建 Baseline。
5. **QEMU 环境修复（算环境修复，1 次）。**
   - 从公开的发行版软件仓库（Debian 或 Ubuntu 官方归档）只读下载一个较新版本（8.2 及以上）的 `qemu-user-static` 包，解压到私有目录后直接调用。不安装、不注册 binfmt、不改宿主机。记录 URL、SHA 和版本。
   - 先跑 Baseline helloworld 回环，必须 PASS；仍然 SIGILL 时记为 BLOCKED_ENV，等真机验证，不再换其他模拟器。
   - Baseline 通过后再跑 Candidate：回环必须 PASS，并且重复注册诊断条数必须与 Baseline 相同。
6. **ABI 双重报告，不改原门槛的结论。**
   - 严格口径（`DT_NEEDED` 有序完全一致、version 需求一致、RPM Requires 一致）照实报告 PASS/FAIL。
   - 另外给出"依赖减少分析"：对每一项被删除的 `DT_NEEDED`，证明 Candidate 库没有任何符号从它导入；镜像使用者强符号 100% 能解析；回环 PASS。
   - 是否接受依赖减少，由 PM 审核后决定，Codex 不得自行把 FAIL 改写成 PASS。
7. **体积 A/B**：表格格式同 D-11。另外单独列出 `.dynstr`、`.text` 和 `.rodata` 的变化。
8. 遵守 `pm/CODEX_TOKEN_RULES.md`。

### D-13 只保留多处定义的"非函数"符号，修复构建根后 Candidate 建一次（2026-12-16，回应 7e8d8d6）

**审核结论（PM 已对照 `d12-*.csv/json` 复算）。**
- 重复注册根因成立：`telemetry.h` 中 5 个 `ResourceQuotaDomain` 指标对象及其 guard，在 `libgrpc++` 和 `libgrpc` 中都是弱定义导出；D-11 把它们本地化后，两个库各初始化一份。根因在**数据对象和 guard**，不在函数。
- **D-12 规则过宽，是 PM 的规格错误。** "多处定义一律保留"把 12,379 个函数也保留了，隐藏条目从 D-11 的 46,204 降到 7,696（只剩 17%）。D-11 实测收益 10,458,796 B，按此比例 D-12 即使构建成功，收益也会大幅缩水。构建失败反而避免了一次低价值构建。
- 函数在多个 DSO 中各留一份本地副本，代码相同，语义不变；唯一差别是跨 DSO 的函数地址比较。数据对象、guard、TLS、typeinfo、vtable 则必须全局唯一。
- PM 另查到：`provider-collisions.csv` 的 203 个与包外库（absl、protobuf）同名的符号中，D-12 map 仍隐藏 21 个，其中 4 个是 `std::vector<std::string>` 等的 typeinfo（`libabsl_flags_parse`）。这类非函数符号也必须保留。
- **构建失败判定为环境问题，map 未进入任何链接，不计为 Candidate 的一次尝试。** D-12 使用了 `--noinit` 复用旧构建根。宿主机 ARM binfmt 的解释器为 `/usr/bin/qemu-arm-binfmt`、flags 只有 `P`（无 `F`），因此解释器必须存在于构建根内部；该注册的时间为 12-14，晚于 D-11。PM 推测：构建根内缺这个解释器，或挂载不全，导致链接时执行 ARM 程序报 ENOENT。这只是假设，需由第 1 步核实。
- QEMU 8.2.2 私有二进制上 Baseline 回环 PASS、0 条诊断，QEMU 环境问题已解决。

1. **只读环境诊断（不构建，一个脚本）。**
   - 从 D-12 的 CMake 配置日志中找出失败的那条测试链接命令，列出 argv[0] 及其在构建根内是否存在。
   - 列出宿主 binfmt `arm` 条目的解释器路径和 flags，以及该路径在 D-12 构建根内是否存在。
   - 列出构建根的 `/proc`、`/dev` 是否已挂载。
   - 结果写成表，给出缺失的确切路径。仍查不到时写 UNKNOWN，照样进入第 4 步。
2. **白名单新规则 D-13 = D-11 map ∪ 以下"非函数"名字。**
   - 范围：OBJECT、TLS、COMMON、NOTYPE，以及 guard（`_ZGV`）、函数内静态（`_ZZ`）、typeinfo 和 typeinfo name（`_ZTI`/`_ZTS`）、vtable/VTT/构造 vtable（`_ZTV`/`_ZTT`/`_ZTC`）。
   - 条件：在 Baseline 中被包内 2 个及以上 DSO（24 个）动态导出定义，**或**同时被镜像中任何包外 DSO 定义。
   - 多处定义的**函数**按 D-11 处理，允许隐藏。
   - 报告：新增名字数，按类型分类；静态估算须计入 `.dynstr`；隐藏条目数，与 D-11 的 46,204 和 D-12 的 7,696 对比。**隐藏条目低于 23,102（D-11 的一半）时停止**，回报 PM，不构建。
   - 另列出"被隐藏的多处定义函数"的数量，作为剩余风险：跨 DSO 函数地址比较的语义可能改变。
3. **预检。** D-12 的 82 行照旧，第 83 行改为"多处定义的非函数符号 100% 保留"，再加第 84 行"与包外 DSO 同名的非函数符号 100% 保留"。全部 PASS 才构建。
4. **Candidate 构建 1 次。** 不用 `--noinit`，使用 D-11 构建成功时的同一启动方式和参数、同一冻结仓库配置、同一快照对，只换 map 文件。构建根由 GBS 自己初始化，不手工修改宿主机或 binfmt。失败就记为 FAIL 并停止。不重建 Baseline。
5. **QEMU。** 用 D-12 已校验的 8.2.2 私有二进制（SHA 同 `d12-qemu-summary.json`）跑 Candidate helloworld 回环：必须 PASS，重复注册诊断条数必须与 Baseline 相同（0）。
6. **ABI 双重报告**，同 D-12 第 6 步：严格口径照实报告；另给出依赖减少分析。Codex 不得自行把 FAIL 改写为 PASS。
7. **体积 A/B**，同 D-11 表格格式；单独列出 `.dynstr`、`.text`、`.rodata` 的变化，并与 D-11 对比。
8. 遵守 `pm/CODEX_TOKEN_RULES.md`。

### D-13a 冻结快照已下架，改用缓存 RPM 建本地仓库后构建（2026-12-16，回应 baf87df）

**审核结论。**
- D-13 预检 84/84 PASS。新增 4,195 个名字，隐藏 36,716 项（D-11 为 46,204），静态估算 6,718,768 B，其中 `.dynstr` 5,984,448 B。规则有效，收益基本保住。
- 仍有 11,911 个多处定义的函数被隐藏，剩余风险是跨 DSO 的函数地址比较。由回环测试和后续的使用者解析检查兜底。
- 构建被阻塞，原因是 PM 的 D-13 prompt 写了"不下载任何新内容"，与第 4 步"沿用 D-11 启动方式"冲突。这是 PM 的措辞错误。
- **PM 已只读核实：** D-11 使用的 `tizen-base-toolchain_20261208.114415` 和 `tizen-unified-toolchain_20261209.132643` 已从 download.tizen.org 的 RBS 目录下架，`repos/standard/` 及 `repomd.xml` 均返回 404；目录列表只剩 12-10 以后的快照。"读取远端冻结元数据"这条路已不存在，改用新快照又会破坏 Baseline 一致性。**唯一可行的是本地仓库。**
- 宿主机已有 `createrepo_c`，无需安装。

1. **建本地仓库（只在私有目录，不动宿主机）。**
   - 按 D-11 的 Base 和 Unified 两个来源，把 159 个缓存 RPM 硬链接或复制到两个本地目录，不改动任何 RPM；用 `createrepo_c` 生成元数据。
   - 两个仓库的顺序和优先级与 D-11 的 `-R` 顺序相同。
   - 构建配置使用保存的项目配置（SHA `4f9f17e1…d4d489`），以 GBS 支持的方式显式传入。
   - 入口校验：两个仓库合计恰好 159 个 RPM，SHA 与 Baseline 清单 100% 一致；配置 SHA 一致。不一致就停止。
2. **Candidate 构建 1 次。**
   - 使用新的构建根目录，不用 `--noinit`；不删除 D-11/D-12 的旧构建根。
   - 除仓库参数和构建配置参数外，其余参数与 D-11 完全相同（`--threads=1`、`-j1`、隔离、`_toolchain_override clang`）。只换 map 文件。
   - 环境修复最多 1 次：如果失败发生在 spec 的 `%build` 开始之前（仓库解析、依赖安装、构建根初始化），可修 1 次，不计为 Candidate 尝试。`%build` 开始之后失败，一律记为 FAIL 并停止。
3. **构建后一致性门槛**（任何一项不过，A/B 结论作废）：
   - Candidate 构建根安装的包清单与 Baseline 清单的 NEVRA 和 SHA 完全一致（159/159）；
   - 三个工具哈希（target clang、target lld、host-accel clang）与 D-11 相同；
   - 单变量 argv 审计：与 D-11 Candidate 相比，只有 map 文件内容不同。
4. 然后按 D-13 第 5–7 步执行：QEMU 8.2.2 回环加诊断条数、ABI 双重报告、体积 A/B（与 D-11 对比）。另外补做镜像中依赖这些库的 ELF 未定义符号 100% 解析检查。
5. **证据保全。** 把 159 个 RPM 的本地仓库和项目配置保留为后续实验的固定输入，后续构建都从这里取，不再依赖远端快照。只提交清单和 SHA，不提交 RPM 本体。
6. 遵守 `pm/CODEX_TOKEN_RULES.md`。
