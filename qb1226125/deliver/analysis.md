# QB 1226125：GCC Unified sandbox 提交失败分析

完成时间：2026-11-11 17:46:18 CST。工作目录：`/home/linhao/lss/qb1226125`。构建链接：[QB 1226125](https://quickbuild.tizen.org/build/1226125)。

**实际失败：10 个不同包名 × 3 架构，共 30 条 failed/ 日志，均判为“我们引起”（指所提交源码版本相对官方参照的回归）**。6 个包是 build_ldflags 宏自引用/递归，共 18 条；4 个包是新 %if 条件解析错误，共 12 条。没有失败进入真正的编译或链接阶段。lmdb 的递归行来自祖先提交，不能归咎于 tip 的 CC 修改。证据逐项见第 2、4 节。

依赖无法解析：aarch64 473、armv7l 470、x86_64 460，共 **1403 个包×架构实例、477 个不同包名**。按本轮缺失依赖记录和官方同 Base 仓库的提供者关系逐边追踪，全部实例至少有一条路径到本轮 Unified 失败包；systemd 影响其中 1381 个实例。各根源分组有重叠，不能相加当总数，详见第 3 节。

预防性检查覆盖全部 58 个指定 tip，并为 lmdb 追溯祖先：发现 **14 处宏兼容问题（13 处 tip 新增 + 1 处祖先遗留）**，其中 10 个包本轮触发，nntrainer、glib-networking、libthai、pulseaudio 4 个包尚未构建到这一步。未发现本轮失败由 GNU ld 不认识某个链接选项造成。

执行边界：未修改源码或 Git 工作区，未推送 Gerrit，未触发/重试/取消/认领 QB 构建。仅 GET 下载、文本解析和离线 rpm --eval 机制实验；没有运行 gbs 或包构建。候选修复仅写方案。按要求仅把 deliver/ 发布到 GitHub main 的 qb1226125/deliver/；raw/ 保留本地。

证据规则：路径相对工作目录，冒号后为原文件行号。evidence 原文前的数字也是原完整日志行号。raw/fetch_manifest.jsonl 保存 URL、UTC 获取时间、HTTP 状态和 SHA256；登录凭据未导出，敏感标记行在保存前清除，保持主日志行序。XML 仓库元数据以下载的 gzip 解压原文保存，并核对 repomd 声明的校验和。所有提交/源码读取均固定 SHA。

## 1. 构建概况、输入和状态核对

| 项目 | 值与证据 |
| --- | --- |
| 项目/路径 | Tizen-Unified-Dev；root/CI_TIZEN/TIZEN/Tizen/Tizen-Unified-Dev/RBS/TRIGGER。raw/full-log.txt:4146；raw/build_overview.html:4 |
| 模式 | Full；Build Reference=Ref. Snapshot。raw/full-log.txt:4147–4150；raw/build_overview.html:781 |
| 开始 | 2026-11-11 05:24:50，QB 页面显示值；raw/build_overview.html:934。页面未显式标时区，GBS 各架构报表 Start Time 则标 +0000（各 report_<arch>.html:32）。 |
| 结束/最终状态 | Failed；页面耗时 2 hours 27 minutes 46 seconds，相加结束为 07:52:36；主日志最终 master 失败时间为 07:52:36,335。raw/build_overview.html:932,936；raw/full-log.txt:23285。 |
| Base 快照 | tizen-base-dev_20261030.061217；raw/full-log.txt:4157,6691；raw/build.xml:4。 |
| Unified 输入 | tizen-unified-dev_20261030.075930（Ref. Snapshot 的 snapshot_num_url）；raw/full-log.txt:4150。unified_path_url 字段本身为空（:4159），不能据此误称没有 Unified 输入。 |
| 输出快照 | tizen-unified-dev_20261111.052449；raw/build.xml:3；raw/full-log.txt:4149。 |

Base 仓库 URL 原文（raw/full-log.txt:4157）：

    standard http://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Dev/tizen-base-dev_20261030.061217/repos/standard

Unified 输入 URL（raw/full-log.txt:4150）：

    http://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930

TARGET_SNAPSHOT_URL（raw/full-log.txt:3768、4149）：

    http://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449

下载时使用相同路径的 HTTPS。

### 1.1 本轮提交清单

BUILD_PKG_LIST_ADD 为空（full-log:1136–1139）；BUILD_PKG_LIST_MODIFY 有 58 行（:1146–1203）；BUILD_PKG_LIST_RM 为空（:1205–1208）。BUILD_PKG_LIST_FILE 只给出构建机路径（:1140–1142），未访问该构建机文件。本次人工修改清单原文如下，完整三列格式见 [packages.tsv](packages.tsv)：

```text
platform/core/api/base-utils@4dd3ec903f770b13af13d0be120d73b6b2006ca7
platform/core/api/diagnostics@77394973fa8001330d3fdcd6fa90832092093451
platform/core/api/mediademuxer@d1d01f617db9f1251df88ec182d5b095cc2dfe02
platform/core/api/mediatransporter@c5e8e22c3ec4e817b4de182fff76fd1cb29e6ec2
platform/core/api/screen-mirroring@92f76d864d0b00339d6e859cda4d0d6b7e603db3
platform/core/api/vine@da77c1ce20744f14338f5f6cede523a15cb88a64
platform/core/api/webrtc@275e937739d52f61151b39ff5b7725cf1c3679bf
platform/core/appfw/app-installers@ec893cbb6db80bac8f039cc4d65c0f8127d216d8
platform/core/appfw/appcore-watch@e2ac46c6864eec119cad678c9810b22562974043
platform/core/appfw/pkgmgr-info@56bd624f5d4e5522f9e98891b5d542046a000b64
platform/core/appfw/united-service@63820bd90af3b8209e6d654af52cac86129de236
platform/core/context/context-common@4502ff6c2f4e60360adf860cacab2ba4c7ebf7ad
platform/core/ml/nntrainer@5f2b64d558c1fa416ba12e0e6f11d138bbaba883
platform/core/multimedia/mmsvc-player@ef657131721f949de5948b9a9459fbaa1be24ccd
platform/core/multimedia/resource-manager@4c3163896209687438b60fa4570d166ae29e6669
platform/core/security/askuser@e945ac0eef00380b67ed5741ccf8cd3fe0d05c54
platform/core/security/yaca@d083800e7b2a00aac9c5f484484fc6b0b6aae236
platform/core/system/argos_watchdog@d927c51b6d9e815fd1478783a3f32ecd77ea84cc
platform/core/system/deviced@ef3e0517b409af54cdbb9b93f9c6e1371f844f7a
platform/core/system/isu@4c6ebc7cc587f39dd8a4fb5d74ef12822f56479c
platform/core/telephony/phonenumber-utils@1998016101818ac1b7301f4c6e41bb7dfd8cc4ff
platform/core/uifw/aurum@88ed4b7736ca18bace39cf33226d355d9f6274f3
platform/core/uifw/dali-adaptor@7eb414dfd3098c670dfb3395a11bf9310abfccab
platform/core/uifw/stt@5c27e782ea5fa70b8e00d2ce7d6830b3785a1e2b
platform/core/uifw/voice-control-elm@b1adc1b9a2b98c7c126b3c92e936f8b7ca7275e4
platform/core/uifw/wayland-extension@148b8177667fb486c3fa9fbf2c69b60b9a9dbf09
platform/framework/web/wrtjs@3085429e72a7118f2a2baac394d589f73ae576d2
platform/hal/api/bluetooth@f93c227d9d9b776e822d3498eac9dea969872d84
platform/hal/api/common@aa0b5a29c148c091c8d64f2f0405025976af1469
platform/hal/api/location@7b74a36d216bb416304105d450cae31e46d54164
platform/hal/api/nfc@f7f34573e75bcbe43b630075bc21c31c1a999443
platform/hal/api/power@c59a5387316949fbbafa4d83a167b676f80e485b
platform/hal/api/radio@ab39c4c0135e7f6ea264e0f787850c9e579cb810
platform/hal/api/tbm@7839deb8082fdebdbb5176d8e4b9aeba5ab31f2a
platform/hal/api/tdm@bd81e3b1c187268acc9b4a82afe438291ea25724
platform/hal/api/wifi@16e91eaec1e9f9c993de0ce8f5ed12d553446a9a
platform/hal/backend/rootstrap@d96d88a218efe3e979e1d467a85bea542b012a05
platform/upstream/dbus@39faf92ef87cc4e27d7cac2958aa90aed3c96363
platform/upstream/glib-networking@19815850770ffdf494e5577cd860813955c705db
platform/upstream/hdf5@74d97764bde7620d89c8265b4681888537edbf4f
platform/upstream/json-glib@5e8f3e28c9e9e49da7a1b86ad3224f18ad3d3889
platform/upstream/lapack@95bf6eb487e0e96215cd939078ddfa671c9658b0
platform/upstream/libdatrie@14cec97aeabadc01a87c1d24540f380cf2b60543
platform/upstream/libphonenumber@a627e8be849cdc64b7ef1ddb38c7fa6882f34536
platform/upstream/libsolv@69c7a9e2518078b734804113b53c6970aeef143c
platform/upstream/libthai@a93b4ed4ca8d33f85485da3a0ee3b2b175a9d807
platform/upstream/libzint@938bc5918fc4978ba415bdef8e6f814d4840a4a4
platform/upstream/libzypp@1958a95150532b023b485910126d8610e1be8621
platform/upstream/lmdb@f2e6c5c8170922720c5602b0cd3b439fe7c9732b
platform/upstream/ne10@2155d56c77a419a0216b748fdee3fd1397298a41
platform/upstream/onnxruntime@f9a0b7bfa6eb9ddd6d57e21abc47d997c3519906
platform/upstream/Open3D@6c275dd4f6ba40bdd53038030a1d8d86dc01cc2c
platform/upstream/openblas@06403032632fcfd63f1353e20e7739110bbd877b
platform/upstream/pulseaudio@4aadcc538e4abc3c30a1e1a332ee07cfba2ec0c7
platform/upstream/systemd@c2c7c9781027056dc92d71faf01cbd5bb7223297
platform/upstream/tbb@ed501a1aca4d877fa872f91b135a1fc7db895cdc
platform/upstream/tolua++@0b71f1cb56eb44e6539a75cd0bef13fb33a07d5c
profile/iot/apps/native/boot-animation-dali@0b61f378566138bb154f2cf1597d7a1f59bf442f
```

每个失败包用报表 Package path 的导出目录名精确匹配主日志 export_src_git_commit_id_path，再取 project/SHA；不是凭相似包名猜 revision。libtbb 对应源码项目 platform/upstream/tbb。原始完整有效输入仍在 full-log；不要把已合并 sandbox 修改的 BUILD_PKG_LIST 当作未修改基线。

### 1.2 实际日志目录与 QB 表格

| 架构 | 报表总数 | 报表成功 | succeeded/ 文件数 | 报表失败 | failed/ 文件数 | Expansion error | excluded | blocked |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| aarch64 | 1024 | 541 | 540 | 10 | 10 | 473 | 未获取 | 未获取 |
| armv7l | 1007 | 527 | 526 | 10 | 10 | 470 | 未获取 | 未获取 |
| x86_64 | 992 | 522 | 521 | 10 | 10 | 460 | 未获取 | 未获取 |
| 合计 | 3023 | 1590 | 1587 | 30 | 30 | 1403 | 未获取 | 未获取 |

原始摘要：raw/report_aarch64.html:47–52、raw/report_armv7l.html:47–52、raw/report_x86_64.html:47–52。实际文件清单在 raw/directories/<架构>_succeeded.html、<架构>_failed.html（第 5 行起，按 href 的 .buildlog.txt 文件计数，URL 解码后去重）。各报表逐包成功/失败列表与 Expansion error 明细均完整解析；1590+30+1403=3023，分别与各架构总数自洽。

**excluded/blocked 未获取，不写成 0**：GBS 报表摘要只有成功、Export Error、Expansion Error、Build Error，逐包结果只列 Succeeded/Failed，未提供 excluded/blocked 栏。原始各架构目录只有 failed/、succeeded/、summary.xml（raw/directories/<架构>_index.html:5–7）；summary.xml:2 只写 status="F" reason="Expansion Error"。主日志没有 excluded/blocked 状态记录。某个输入未出现在报表中，不足以断言它被 excluded。三个架构 Export Error 均为 0（各 report_<arch>.html:50）。

成功数差异不是新增失败：报表分别有 python-pycurl、python3-pycurl 两条成功记录，但快照日志目录只发布 python-pycurl.buildlog.txt，没有 python3-pycurl.buildlog.txt（直接请求三架构均 HTTP 404，见获取清单）。QB 附件仍保存了 python3-pycurl 的完整成功日志。两种包的结束行都写同一个 spec 名 python-pycurl.spec：

| 架构 | 两条成功记录 | 公开目录成功结束行 | QB 附件成功结束行 |
| --- | --- | --- | --- |
| aarch64 | `raw/report_aarch64.html:6862,5582` | `raw/logs/succeeded/aarch64/python-pycurl.log:901` [   78s] ip-192-168-56-145 finished "build python-pycurl.spec" at Wed Nov 11 05:52:30 UTC 2026. | `raw/alternate_logs/aarch64/python3-pycurl.log:925` [  138s] ip-192-168-56-145 finished "build python-pycurl.spec" at Wed Nov 11 06:23:33 UTC 2026. |
| armv7l | `raw/report_armv7l.html:4628,4908` | `raw/logs/succeeded/armv7l/python-pycurl.log:897` [   65s] ip-192-168-56-60 finished "build python-pycurl.spec" at Wed Nov 11 05:50:28 UTC 2026. | `raw/alternate_logs/armv7l/python3-pycurl.log:917` [  102s] ip-192-168-56-60 finished "build python-pycurl.spec" at Wed Nov 11 06:08:32 UTC 2026. |
| x86_64 | `raw/report_x86_64.html:4328,5392` | `raw/logs/succeeded/x86_64/python-pycurl.log:880` [   23s] ip-192-168-56-183 finished "build python-pycurl.spec" at Wed Nov 11 05:41:00 UTC 2026. | `raw/alternate_logs/x86_64/python3-pycurl.log:914` [   32s] ip-192-168-56-183 finished "build python-pycurl.spec" at Wed Nov 11 05:43:23 UTC 2026. |

因此“实际发布成功日志数”与“报表成功记录数”应分别保留。这里不把发布差异伪造成 python3-pycurl 构建失败，也不声称已验证日志发布器内部的覆盖/去重实现。dali2/dali、lottie-player/rlottie 等另有显示名与日志文件名差异，不能直接拿两个名字集合差集当作失败包清单。

## 2. 每个真正失败包的逐架构证据与归因

### 2.1 官方参照是否符合条件

使用本轮本身指定的官方 Unified 输入快照 `tizen-unified-dev_20261030.075930`。其 raw/reference/build.xml:4 明确写 Base=`tizen-base-dev_20261030.061217`，与本轮一致，避免上一轮仅同名 reference 别名造成的歧义。官方 raw/reference/manifest.xml 的 58 个对应项目 SHA 均不同于本轮清单；逐项目记录保存在 raw/submissions.json。

本轮 30 条失败对应的官方 30 条日志全部存在于 succeeded/，均含 Wrote: 产物和正常 finished 结束行；本节逐条列出来源。还比对了每条日志前部的 RPM、binutils、GCC 版本/发布号，30/30 三项均一致（raw/failures.json 保存两侧原始行号）。例如 aarch64 hdf5 的本轮与参照各自 :105、:115、:116 都是 binutils-2.43-1.22、gcc-14.2.0-1.23、rpm-4.14.1.1-2.3。这里的环境相同只指声明 Base 和核对的三项，不声称所有机器状态都完全相同。

归因证据是“确定 Base 的官方成功参照 + 精确 revision 的新增/祖先宏改动 + 本轮第一错误与对应代码机制一致”。没有执行回退重构或三组合构建，故只判定本次观察到的阻断来自提交源码，不承诺修复后不会暴露新的错误。

### 2.2 第一错误正文分组

| 组 | 第一错误（去除耗时前缀） | 不同包名 | 架构实例 | 阶段/判定 |
| --- | --- | --- | --- | --- |
| R1 | error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration. | hdf5, lapack, lmdb, onnxruntime, openblas, yaca | 18 | spec 宏展开；我们引起（lmdb 为祖先遗留） |
| R2 | error: parse error in expression | libdatrie, libsolv, libtbb, systemd | 12 | spec 条件解析；我们引起 |

本轮恰好 30 条失败日志、10 个包名，下面仍逐架构提供全部证据，不用代表样本替代其余日志。R1 后续 shell EOF/Bad exit status 是宏展开损坏后的症状；onnxruntime 的 bogus date 警告、openblas 的 Obsoletes 警告不是第一条真正错误。

### 2.3.1 hdf5 / aarch64

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[hdf5.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/aarch64/failed/hdf5.buildlog.txt)。首错：`raw/logs/aarch64/hdf5.log:156`；前后最多各 40 行原文：[evidence/hdf5_aarch64.txt](evidence/hdf5_aarch64.txt)，原行范围 116–175。错误后不足 40 行是原日志已到 EOF，不补造行。

[   25s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/hdf5@74d97764bde7620d89c8265b4681888537edbf4f`（full-log:1185）。Package path 精确导出匹配：raw/report_aarch64.html:2966 → raw/full-log.txt:5788。相关代码为 P04，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[hdf5 / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/aarch64/succeeded/hdf5.buildlog.txt)。官方快照对应源码为 `d9910744476d5f9aa602d5b06611e6652d1bbaf4`（raw/reference/manifest.xml:584）。参照产物 `raw/reference/logs/aarch64/hdf5.log:11974`，正常结束 `raw/reference/logs/aarch64/hdf5.log:12005`：

[ 1371s] ip-192-168-56-192 finished "build hdf5.spec" at Fri Oct 30 09:35:47 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.2 lapack / aarch64

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[lapack.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/aarch64/failed/lapack.buildlog.txt)。首错：`raw/logs/aarch64/lapack.log:160`；前后最多各 40 行原文：[evidence/lapack_aarch64.txt](evidence/lapack_aarch64.txt)，原行范围 120–177。错误后不足 40 行是原日志已到 EOF，不补造行。

[   14s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/lapack@95bf6eb487e0e96215cd939078ddfa671c9658b0`（full-log:1187）。Package path 精确导出匹配：raw/report_aarch64.html:2958 → raw/full-log.txt:5802。相关代码为 P05，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[lapack / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/aarch64/succeeded/lapack.buildlog.txt)。官方快照对应源码为 `4f4bd05001b7a98fbb4f8b9f1df62f26207774fb`（raw/reference/manifest.xml:597）。参照产物 `raw/reference/logs/aarch64/lapack.log:30648`，正常结束 `raw/reference/logs/aarch64/lapack.log:30677`：

[  701s] ip-192-168-56-192 finished "build lapack.spec" at Fri Oct 30 08:34:06 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.3 libdatrie / aarch64

阶段：**spec 解析/宏展开**（新增 %if 条件报错，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[libdatrie.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/aarch64/failed/libdatrie.buildlog.txt)。首错：`raw/logs/aarch64/libdatrie.log:151`；前后最多各 40 行原文：[evidence/libdatrie_aarch64.txt](evidence/libdatrie_aarch64.txt)，原行范围 111–157。错误后不足 40 行是原日志已到 EOF，不补造行。

[   19s] error: parse error in expression

152: [   19s] error: /home/abuild/rpmbuild/SOURCES/libdatrie.spec:3: bad %if condition

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/libdatrie@14cec97aeabadc01a87c1d24540f380cf2b60543`（full-log:1188）。Package path 精确导出匹配：raw/report_aarch64.html:2974 → raw/full-log.txt:5811。相关代码为 P06，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[libdatrie / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/aarch64/succeeded/libdatrie.buildlog.txt)。官方快照对应源码为 `286243abcf12b927248a69c6ab7255c490412a67`（raw/reference/manifest.xml:607）。参照产物 `raw/reference/logs/aarch64/libdatrie.log:601`，正常结束 `raw/reference/logs/aarch64/libdatrie.log:618`：

[  250s] ip-192-168-56-192 finished "build libdatrie.spec" at Fri Oct 30 08:54:35 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.4 libsolv / aarch64

阶段：**spec 解析/宏展开**（新增 %if 条件报错，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[libsolv.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/aarch64/failed/libsolv.buildlog.txt)。首错：`raw/logs/aarch64/libsolv.log:189`；前后最多各 40 行原文：[evidence/libsolv_aarch64.txt](evidence/libsolv_aarch64.txt)，原行范围 149–195。错误后不足 40 行是原日志已到 EOF，不补造行。

[   36s] error: parse error in expression

190: [   36s] error: /home/abuild/rpmbuild/SOURCES/libsolv.spec:3: bad %if condition

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/libsolv@69c7a9e2518078b734804113b53c6970aeef143c`（full-log:1190）。Package path 精确导出匹配：raw/report_aarch64.html:2942 → raw/full-log.txt:5846。相关代码为 P07，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[libsolv / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/aarch64/succeeded/libsolv.buildlog.txt)。官方快照对应源码为 `8885662f0a68bb44d81c515688575567bb534336`（raw/reference/manifest.xml:627）。参照产物 `raw/reference/logs/aarch64/libsolv.log:2049`，正常结束 `raw/reference/logs/aarch64/libsolv.log:2071`：

[  249s] ip-192-168-56-192 finished "build libsolv.spec" at Fri Oct 30 09:10:13 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.5 libtbb / aarch64

阶段：**spec 解析/宏展开**（新增 %if 条件报错，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[libtbb.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/aarch64/failed/libtbb.buildlog.txt)。首错：`raw/logs/aarch64/libtbb.log:144`；前后最多各 40 行原文：[evidence/libtbb_aarch64.txt](evidence/libtbb_aarch64.txt)，原行范围 104–150。错误后不足 40 行是原日志已到 EOF，不补造行。

[   13s] error: parse error in expression

145: [   13s] error: /home/abuild/rpmbuild/SOURCES/libtbb.spec:34: bad %if condition

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/tbb@ed501a1aca4d877fa872f91b135a1fc7db895cdc`（full-log:1201）。Package path 精确导出匹配：raw/report_aarch64.html:2990 → raw/full-log.txt:6161。相关代码为 P14，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[libtbb / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/aarch64/succeeded/libtbb.buildlog.txt)。官方快照对应源码为 `a382d9d4ba46b1ac067331c629b939b2e39fc1a9`（raw/reference/manifest.xml:959）。参照产物 `raw/reference/logs/aarch64/libtbb.log:1149`，正常结束 `raw/reference/logs/aarch64/libtbb.log:1164`：

[  232s] ip-192-168-56-192 finished "build libtbb.spec" at Fri Oct 30 08:26:45 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.6 lmdb / aarch64

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**；本次提交版本继承祖先宏缺陷，非 tip 的 CC 修改直接造成。

本轮日志 URL：[lmdb.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/aarch64/failed/lmdb.buildlog.txt)。首错：`raw/logs/aarch64/lmdb.log:183`；前后最多各 40 行原文：[evidence/lmdb_aarch64.txt](evidence/lmdb_aarch64.txt)，原行范围 143–200。错误后不足 40 行是原日志已到 EOF，不补造行。

[   23s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/lmdb@f2e6c5c8170922720c5602b0cd3b439fe7c9732b`（full-log:1194）。Package path 精确导出匹配：raw/report_aarch64.html:2998 → raw/full-log.txt:5854。相关代码为 P09，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[lmdb / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/aarch64/succeeded/lmdb.buildlog.txt)。官方快照对应源码为 `80d8d65f7c2a3140534b1ad8102227d60056bb86`（raw/reference/manifest.xml:648）。参照产物 `raw/reference/logs/aarch64/lmdb.log:371`，正常结束 `raw/reference/logs/aarch64/lmdb.log:388`：

[   53s] ip-192-168-56-192 finished "build lmdb.spec" at Fri Oct 30 09:16:05 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.7 onnxruntime / aarch64

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[onnxruntime.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/aarch64/failed/onnxruntime.buildlog.txt)。首错：`raw/logs/aarch64/onnxruntime.log:9278`；前后最多各 40 行原文：[evidence/onnxruntime_aarch64.txt](evidence/onnxruntime_aarch64.txt)，原行范围 9238–9296。错误后不足 40 行是原日志已到 EOF，不补造行。

[   31s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/onnxruntime@f9a0b7bfa6eb9ddd6d57e21abc47d997c3519906`（full-log:1196）。Package path 精确导出匹配：raw/report_aarch64.html:2934 → raw/full-log.txt:5889。相关代码为 P10，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[onnxruntime / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/aarch64/succeeded/onnxruntime.buildlog.txt)。官方快照对应源码为 `240b59d913d4608d256056d08c36884d5a168c33`（raw/reference/manifest.xml:674）。参照产物 `raw/reference/logs/aarch64/onnxruntime.log:11980`，正常结束 `raw/reference/logs/aarch64/onnxruntime.log:11996`：

[ 1458s] ip-192-168-56-192 finished "build onnxruntime.spec" at Fri Oct 30 08:51:56 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.8 openblas / aarch64

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[openblas.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/aarch64/failed/openblas.buildlog.txt)。首错：`raw/logs/aarch64/openblas.log:176`；前后最多各 40 行原文：[evidence/openblas_aarch64.txt](evidence/openblas_aarch64.txt)，原行范围 136–197。错误后不足 40 行是原日志已到 EOF，不补造行。

[   15s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/openblas@06403032632fcfd63f1353e20e7739110bbd877b`（full-log:1198）。Package path 精确导出匹配：raw/report_aarch64.html:2926 → raw/full-log.txt:5926。相关代码为 P11，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[openblas / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/aarch64/succeeded/openblas.buildlog.txt)。官方快照对应源码为 `7e5bd8aafc7212a0badd98d229a01afd9d37a1cf`（raw/reference/manifest.xml:676）。参照产物 `raw/reference/logs/aarch64/openblas.log:45814`，正常结束 `raw/reference/logs/aarch64/openblas.log:45838`：

[ 1290s] ip-192-168-56-192 finished "build openblas.spec" at Fri Oct 30 08:43:56 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.9 systemd / aarch64

阶段：**spec 解析/宏展开**（新增 %if 条件报错，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[systemd.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/aarch64/failed/systemd.buildlog.txt)。首错：`raw/logs/aarch64/systemd.log:260`；前后最多各 40 行原文：[evidence/systemd_aarch64.txt](evidence/systemd_aarch64.txt)，原行范围 220–266。错误后不足 40 行是原日志已到 EOF，不补造行。

[   72s] error: parse error in expression

261: [   72s] error: /home/abuild/rpmbuild/SOURCES/systemd.spec:323: bad %if condition

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/systemd@c2c7c9781027056dc92d71faf01cbd5bb7223297`（full-log:1200）。Package path 精确导出匹配：raw/report_aarch64.html:2982 → raw/full-log.txt:6176。相关代码为 P13，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[systemd / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/aarch64/succeeded/systemd.buildlog.txt)。官方快照对应源码为 `317f5070936f11bea121e1f9fa6c16492b520902`（raw/reference/manifest.xml:957）。参照产物 `raw/reference/logs/aarch64/systemd.log:9131`，正常结束 `raw/reference/logs/aarch64/systemd.log:9158`：

[ 1009s] ip-192-168-56-192 finished "build systemd.spec" at Fri Oct 30 09:45:23 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.10 yaca / aarch64

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[yaca.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/aarch64/failed/yaca.buildlog.txt)。首错：`raw/logs/aarch64/yaca.log:260`；前后最多各 40 行原文：[evidence/yaca_aarch64.txt](evidence/yaca_aarch64.txt)，原行范围 220–277。错误后不足 40 行是原日志已到 EOF，不补造行。

[   46s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/core/security/yaca@d083800e7b2a00aac9c5f484484fc6b0b6aae236`（full-log:1162）。Package path 精确导出匹配：raw/report_aarch64.html:2950 → raw/full-log.txt:5533。相关代码为 P02，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[yaca / aarch64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/aarch64/succeeded/yaca.buildlog.txt)。官方快照对应源码为 `7d15808625be1517afbd37693e42cd7be0d4c464`（raw/reference/manifest.xml:296）。参照产物 `raw/reference/logs/aarch64/yaca.log:1346`，正常结束 `raw/reference/logs/aarch64/yaca.log:1366`：

[  245s] ip-192-168-56-192 finished "build yaca.spec" at Fri Oct 30 08:48:14 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.11 hdf5 / armv7l

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[hdf5.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/armv7l/failed/hdf5.buildlog.txt)。首错：`raw/logs/armv7l/hdf5.log:158`；前后最多各 40 行原文：[evidence/hdf5_armv7l.txt](evidence/hdf5_armv7l.txt)，原行范围 118–177。错误后不足 40 行是原日志已到 EOF，不补造行。

[   17s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/hdf5@74d97764bde7620d89c8265b4681888537edbf4f`（full-log:1185）。Package path 精确导出匹配：raw/report_armv7l.html:2956 → raw/full-log.txt:5788。相关代码为 P04，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[hdf5 / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/armv7l/succeeded/hdf5.buildlog.txt)。官方快照对应源码为 `d9910744476d5f9aa602d5b06611e6652d1bbaf4`（raw/reference/manifest.xml:584）。参照产物 `raw/reference/logs/armv7l/hdf5.log:52686`，正常结束 `raw/reference/logs/armv7l/hdf5.log:52717`：

[  913s] ip-192-168-56-168 finished "build hdf5.spec" at Fri Oct 30 09:12:22 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.12 lapack / armv7l

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[lapack.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/armv7l/failed/lapack.buildlog.txt)。首错：`raw/logs/armv7l/lapack.log:160`；前后最多各 40 行原文：[evidence/lapack_armv7l.txt](evidence/lapack_armv7l.txt)，原行范围 120–177。错误后不足 40 行是原日志已到 EOF，不补造行。

[   15s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/lapack@95bf6eb487e0e96215cd939078ddfa671c9658b0`（full-log:1187）。Package path 精确导出匹配：raw/report_armv7l.html:2940 → raw/full-log.txt:5802。相关代码为 P05，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[lapack / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/armv7l/succeeded/lapack.buildlog.txt)。官方快照对应源码为 `4f4bd05001b7a98fbb4f8b9f1df62f26207774fb`（raw/reference/manifest.xml:597）。参照产物 `raw/reference/logs/armv7l/lapack.log:27473`，正常结束 `raw/reference/logs/armv7l/lapack.log:27502`：

[  701s] ip-192-168-56-168 finished "build lapack.spec" at Fri Oct 30 08:33:22 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.13 libdatrie / armv7l

阶段：**spec 解析/宏展开**（新增 %if 条件报错，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[libdatrie.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/armv7l/failed/libdatrie.buildlog.txt)。首错：`raw/logs/armv7l/libdatrie.log:165`；前后最多各 40 行原文：[evidence/libdatrie_armv7l.txt](evidence/libdatrie_armv7l.txt)，原行范围 125–171。错误后不足 40 行是原日志已到 EOF，不补造行。

[   18s] error: parse error in expression

166: [   18s] error: /home/abuild/rpmbuild/SOURCES/libdatrie.spec:3: bad %if condition

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/libdatrie@14cec97aeabadc01a87c1d24540f380cf2b60543`（full-log:1188）。Package path 精确导出匹配：raw/report_armv7l.html:2972 → raw/full-log.txt:5811。相关代码为 P06，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[libdatrie / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/armv7l/succeeded/libdatrie.buildlog.txt)。官方快照对应源码为 `286243abcf12b927248a69c6ab7255c490412a67`（raw/reference/manifest.xml:607）。参照产物 `raw/reference/logs/armv7l/libdatrie.log:612`，正常结束 `raw/reference/logs/armv7l/libdatrie.log:629`：

[  179s] ip-192-168-56-168 finished "build libdatrie.spec" at Fri Oct 30 08:49:36 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.14 libsolv / armv7l

阶段：**spec 解析/宏展开**（新增 %if 条件报错，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[libsolv.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/armv7l/failed/libsolv.buildlog.txt)。首错：`raw/logs/armv7l/libsolv.log:173`；前后最多各 40 行原文：[evidence/libsolv_armv7l.txt](evidence/libsolv_armv7l.txt)，原行范围 133–179。错误后不足 40 行是原日志已到 EOF，不补造行。

[   22s] error: parse error in expression

174: [   22s] error: /home/abuild/rpmbuild/SOURCES/libsolv.spec:3: bad %if condition

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/libsolv@69c7a9e2518078b734804113b53c6970aeef143c`（full-log:1190）。Package path 精确导出匹配：raw/report_armv7l.html:2908 → raw/full-log.txt:5846。相关代码为 P07，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[libsolv / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/armv7l/succeeded/libsolv.buildlog.txt)。官方快照对应源码为 `8885662f0a68bb44d81c515688575567bb534336`（raw/reference/manifest.xml:627）。参照产物 `raw/reference/logs/armv7l/libsolv.log:2082`，正常结束 `raw/reference/logs/armv7l/libsolv.log:2104`：

[  165s] ip-192-168-56-168 finished "build libsolv.spec" at Fri Oct 30 09:01:26 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.15 libtbb / armv7l

阶段：**spec 解析/宏展开**（新增 %if 条件报错，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[libtbb.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/armv7l/failed/libtbb.buildlog.txt)。首错：`raw/logs/armv7l/libtbb.log:134`；前后最多各 40 行原文：[evidence/libtbb_armv7l.txt](evidence/libtbb_armv7l.txt)，原行范围 94–140。错误后不足 40 行是原日志已到 EOF，不补造行。

[   11s] error: parse error in expression

135: [   11s] error: /home/abuild/rpmbuild/SOURCES/libtbb.spec:34: bad %if condition

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/tbb@ed501a1aca4d877fa872f91b135a1fc7db895cdc`（full-log:1201）。Package path 精确导出匹配：raw/report_armv7l.html:2932 → raw/full-log.txt:6161。相关代码为 P14，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[libtbb / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/armv7l/succeeded/libtbb.buildlog.txt)。官方快照对应源码为 `a382d9d4ba46b1ac067331c629b939b2e39fc1a9`（raw/reference/manifest.xml:959）。参照产物 `raw/reference/logs/armv7l/libtbb.log:1128`，正常结束 `raw/reference/logs/armv7l/libtbb.log:1143`：

[  176s] ip-192-168-56-168 finished "build libtbb.spec" at Fri Oct 30 08:25:01 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.16 lmdb / armv7l

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**；本次提交版本继承祖先宏缺陷，非 tip 的 CC 修改直接造成。

本轮日志 URL：[lmdb.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/armv7l/failed/lmdb.buildlog.txt)。首错：`raw/logs/armv7l/lmdb.log:186`；前后最多各 40 行原文：[evidence/lmdb_armv7l.txt](evidence/lmdb_armv7l.txt)，原行范围 146–203。错误后不足 40 行是原日志已到 EOF，不补造行。

[   13s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/lmdb@f2e6c5c8170922720c5602b0cd3b439fe7c9732b`（full-log:1194）。Package path 精确导出匹配：raw/report_armv7l.html:2924 → raw/full-log.txt:5854。相关代码为 P09，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[lmdb / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/armv7l/succeeded/lmdb.buildlog.txt)。官方快照对应源码为 `80d8d65f7c2a3140534b1ad8102227d60056bb86`（raw/reference/manifest.xml:648）。参照产物 `raw/reference/logs/armv7l/lmdb.log:402`，正常结束 `raw/reference/logs/armv7l/lmdb.log:419`：

[   45s] ip-192-168-56-168 finished "build lmdb.spec" at Fri Oct 30 08:59:33 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.17 onnxruntime / armv7l

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[onnxruntime.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/armv7l/failed/onnxruntime.buildlog.txt)。首错：`raw/logs/armv7l/onnxruntime.log:9281`；前后最多各 40 行原文：[evidence/onnxruntime_armv7l.txt](evidence/onnxruntime_armv7l.txt)，原行范围 9241–9299。错误后不足 40 行是原日志已到 EOF，不补造行。

[   26s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/onnxruntime@f9a0b7bfa6eb9ddd6d57e21abc47d997c3519906`（full-log:1196）。Package path 精确导出匹配：raw/report_armv7l.html:2948 → raw/full-log.txt:5889。相关代码为 P10，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[onnxruntime / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/armv7l/succeeded/onnxruntime.buildlog.txt)。官方快照对应源码为 `240b59d913d4608d256056d08c36884d5a168c33`（raw/reference/manifest.xml:674）。参照产物 `raw/reference/logs/armv7l/onnxruntime.log:22051`，正常结束 `raw/reference/logs/armv7l/onnxruntime.log:22067`：

[ 1332s] ip-192-168-56-168 finished "build onnxruntime.spec" at Fri Oct 30 08:47:06 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.18 openblas / armv7l

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[openblas.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/armv7l/failed/openblas.buildlog.txt)。首错：`raw/logs/armv7l/openblas.log:170`；前后最多各 40 行原文：[evidence/openblas_armv7l.txt](evidence/openblas_armv7l.txt)，原行范围 130–191。错误后不足 40 行是原日志已到 EOF，不补造行。

[   19s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/openblas@06403032632fcfd63f1353e20e7739110bbd877b`（full-log:1198）。Package path 精确导出匹配：raw/report_armv7l.html:2980 → raw/full-log.txt:5926。相关代码为 P11，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[openblas / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/armv7l/succeeded/openblas.buildlog.txt)。官方快照对应源码为 `7e5bd8aafc7212a0badd98d229a01afd9d37a1cf`（raw/reference/manifest.xml:676）。参照产物 `raw/reference/logs/armv7l/openblas.log:678288`，正常结束 `raw/reference/logs/armv7l/openblas.log:678312`：

[ 1332s] ip-192-168-56-168 finished "build openblas.spec" at Fri Oct 30 08:43:59 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.19 systemd / armv7l

阶段：**spec 解析/宏展开**（新增 %if 条件报错，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[systemd.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/armv7l/failed/systemd.buildlog.txt)。首错：`raw/logs/armv7l/systemd.log:260`；前后最多各 40 行原文：[evidence/systemd_armv7l.txt](evidence/systemd_armv7l.txt)，原行范围 220–266。错误后不足 40 行是原日志已到 EOF，不补造行。

[   34s] error: parse error in expression

261: [   34s] error: /home/abuild/rpmbuild/SOURCES/systemd.spec:323: bad %if condition

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/systemd@c2c7c9781027056dc92d71faf01cbd5bb7223297`（full-log:1200）。Package path 精确导出匹配：raw/report_armv7l.html:2916 → raw/full-log.txt:6176。相关代码为 P13，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[systemd / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/armv7l/succeeded/systemd.buildlog.txt)。官方快照对应源码为 `317f5070936f11bea121e1f9fa6c16492b520902`（raw/reference/manifest.xml:957）。参照产物 `raw/reference/logs/armv7l/systemd.log:9825`，正常结束 `raw/reference/logs/armv7l/systemd.log:9852`：

[  615s] ip-192-168-56-168 finished "build systemd.spec" at Fri Oct 30 09:23:57 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.20 yaca / armv7l

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[yaca.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/armv7l/failed/yaca.buildlog.txt)。首错：`raw/logs/armv7l/yaca.log:273`；前后最多各 40 行原文：[evidence/yaca_armv7l.txt](evidence/yaca_armv7l.txt)，原行范围 233–290。错误后不足 40 行是原日志已到 EOF，不补造行。

[   47s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/core/security/yaca@d083800e7b2a00aac9c5f484484fc6b0b6aae236`（full-log:1162）。Package path 精确导出匹配：raw/report_armv7l.html:2964 → raw/full-log.txt:5533。相关代码为 P02，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[yaca / armv7l](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/armv7l/succeeded/yaca.buildlog.txt)。官方快照对应源码为 `7d15808625be1517afbd37693e42cd7be0d4c464`（raw/reference/manifest.xml:296）。参照产物 `raw/reference/logs/armv7l/yaca.log:1356`，正常结束 `raw/reference/logs/armv7l/yaca.log:1376`：

[  203s] ip-192-168-56-168 finished "build yaca.spec" at Fri Oct 30 08:46:07 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.21 hdf5 / x86_64

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[hdf5.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/x86_64/failed/hdf5.buildlog.txt)。首错：`raw/logs/x86_64/hdf5.log:157`；前后最多各 40 行原文：[evidence/hdf5_x86_64.txt](evidence/hdf5_x86_64.txt)，原行范围 117–176。错误后不足 40 行是原日志已到 EOF，不补造行。

[   25s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/hdf5@74d97764bde7620d89c8265b4681888537edbf4f`（full-log:1185）。Package path 精确导出匹配：raw/report_x86_64.html:2912 → raw/full-log.txt:5788。相关代码为 P04，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[hdf5 / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/x86_64/succeeded/hdf5.buildlog.txt)。官方快照对应源码为 `d9910744476d5f9aa602d5b06611e6652d1bbaf4`（raw/reference/manifest.xml:584）。参照产物 `raw/reference/logs/x86_64/hdf5.log:11983`，正常结束 `raw/reference/logs/x86_64/hdf5.log:12014`：

[  660s] ip-192-168-56-157 finished "build hdf5.spec" at Fri Oct 30 08:59:13 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.22 lapack / x86_64

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[lapack.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/x86_64/failed/lapack.buildlog.txt)。首错：`raw/logs/x86_64/lapack.log:160`；前后最多各 40 行原文：[evidence/lapack_x86_64.txt](evidence/lapack_x86_64.txt)，原行范围 120–177。错误后不足 40 行是原日志已到 EOF，不补造行。

[   23s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/lapack@95bf6eb487e0e96215cd939078ddfa671c9658b0`（full-log:1187）。Package path 精确导出匹配：raw/report_x86_64.html:2856 → raw/full-log.txt:5802。相关代码为 P05，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[lapack / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/x86_64/succeeded/lapack.buildlog.txt)。官方快照对应源码为 `4f4bd05001b7a98fbb4f8b9f1df62f26207774fb`（raw/reference/manifest.xml:597）。参照产物 `raw/reference/logs/x86_64/lapack.log:27159`，正常结束 `raw/reference/logs/x86_64/lapack.log:27188`：

[  619s] ip-192-168-56-157 finished "build lapack.spec" at Fri Oct 30 08:31:48 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.23 libdatrie / x86_64

阶段：**spec 解析/宏展开**（新增 %if 条件报错，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[libdatrie.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/x86_64/failed/libdatrie.buildlog.txt)。首错：`raw/logs/x86_64/libdatrie.log:132`；前后最多各 40 行原文：[evidence/libdatrie_x86_64.txt](evidence/libdatrie_x86_64.txt)，原行范围 92–138。错误后不足 40 行是原日志已到 EOF，不补造行。

[    5s] error: parse error in expression

133: [    5s] error: /home/abuild/rpmbuild/SOURCES/libdatrie.spec:3: bad %if condition

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/libdatrie@14cec97aeabadc01a87c1d24540f380cf2b60543`（full-log:1188）。Package path 精确导出匹配：raw/report_x86_64.html:2904 → raw/full-log.txt:5811。相关代码为 P06，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[libdatrie / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/x86_64/succeeded/libdatrie.buildlog.txt)。官方快照对应源码为 `286243abcf12b927248a69c6ab7255c490412a67`（raw/reference/manifest.xml:607）。参照产物 `raw/reference/logs/x86_64/libdatrie.log:614`，正常结束 `raw/reference/logs/x86_64/libdatrie.log:631`：

[   62s] ip-192-168-56-157 finished "build libdatrie.spec" at Fri Oct 30 08:38:19 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.24 libsolv / x86_64

阶段：**spec 解析/宏展开**（新增 %if 条件报错，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[libsolv.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/x86_64/failed/libsolv.buildlog.txt)。首错：`raw/logs/x86_64/libsolv.log:194`；前后最多各 40 行原文：[evidence/libsolv_x86_64.txt](evidence/libsolv_x86_64.txt)，原行范围 154–200。错误后不足 40 行是原日志已到 EOF，不补造行。

[   37s] error: parse error in expression

195: [   37s] error: /home/abuild/rpmbuild/SOURCES/libsolv.spec:3: bad %if condition

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/libsolv@69c7a9e2518078b734804113b53c6970aeef143c`（full-log:1190）。Package path 精确导出匹配：raw/report_x86_64.html:2864 → raw/full-log.txt:5846。相关代码为 P07，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[libsolv / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/x86_64/succeeded/libsolv.buildlog.txt)。官方快照对应源码为 `8885662f0a68bb44d81c515688575567bb534336`（raw/reference/manifest.xml:627）。参照产物 `raw/reference/logs/x86_64/libsolv.log:2035`，正常结束 `raw/reference/logs/x86_64/libsolv.log:2057`：

[  167s] ip-192-168-56-157 finished "build libsolv.spec" at Fri Oct 30 08:41:58 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.25 libtbb / x86_64

阶段：**spec 解析/宏展开**（新增 %if 条件报错，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[libtbb.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/x86_64/failed/libtbb.buildlog.txt)。首错：`raw/logs/x86_64/libtbb.log:134`；前后最多各 40 行原文：[evidence/libtbb_x86_64.txt](evidence/libtbb_x86_64.txt)，原行范围 94–140。错误后不足 40 行是原日志已到 EOF，不补造行。

[   15s] error: parse error in expression

135: [   15s] error: /home/abuild/rpmbuild/SOURCES/libtbb.spec:34: bad %if condition

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/tbb@ed501a1aca4d877fa872f91b135a1fc7db895cdc`（full-log:1201）。Package path 精确导出匹配：raw/report_x86_64.html:2896 → raw/full-log.txt:6161。相关代码为 P14，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[libtbb / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/x86_64/succeeded/libtbb.buildlog.txt)。官方快照对应源码为 `a382d9d4ba46b1ac067331c629b939b2e39fc1a9`（raw/reference/manifest.xml:959）。参照产物 `raw/reference/logs/x86_64/libtbb.log:1151`，正常结束 `raw/reference/logs/x86_64/libtbb.log:1166`：

[  456s] ip-192-168-56-157 finished "build libtbb.spec" at Fri Oct 30 08:29:45 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.26 lmdb / x86_64

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**；本次提交版本继承祖先宏缺陷，非 tip 的 CC 修改直接造成。

本轮日志 URL：[lmdb.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/x86_64/failed/lmdb.buildlog.txt)。首错：`raw/logs/x86_64/lmdb.log:179`；前后最多各 40 行原文：[evidence/lmdb_x86_64.txt](evidence/lmdb_x86_64.txt)，原行范围 139–196。错误后不足 40 行是原日志已到 EOF，不补造行。

[   13s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/lmdb@f2e6c5c8170922720c5602b0cd3b439fe7c9732b`（full-log:1194）。Package path 精确导出匹配：raw/report_x86_64.html:2920 → raw/full-log.txt:5854。相关代码为 P09，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[lmdb / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/x86_64/succeeded/lmdb.buildlog.txt)。官方快照对应源码为 `80d8d65f7c2a3140534b1ad8102227d60056bb86`（raw/reference/manifest.xml:648）。参照产物 `raw/reference/logs/x86_64/lmdb.log:366`，正常结束 `raw/reference/logs/x86_64/lmdb.log:383`：

[   51s] ip-192-168-56-157 finished "build lmdb.spec" at Fri Oct 30 08:50:24 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.27 onnxruntime / x86_64

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[onnxruntime.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/x86_64/failed/onnxruntime.buildlog.txt)。首错：`raw/logs/x86_64/onnxruntime.log:9277`；前后最多各 40 行原文：[evidence/onnxruntime_x86_64.txt](evidence/onnxruntime_x86_64.txt)，原行范围 9237–9295。错误后不足 40 行是原日志已到 EOF，不补造行。

[   28s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/onnxruntime@f9a0b7bfa6eb9ddd6d57e21abc47d997c3519906`（full-log:1196）。Package path 精确导出匹配：raw/report_x86_64.html:2888 → raw/full-log.txt:5889。相关代码为 P10，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[onnxruntime / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/x86_64/succeeded/onnxruntime.buildlog.txt)。官方快照对应源码为 `240b59d913d4608d256056d08c36884d5a168c33`（raw/reference/manifest.xml:674）。参照产物 `raw/reference/logs/x86_64/onnxruntime.log:11955`，正常结束 `raw/reference/logs/x86_64/onnxruntime.log:11971`：

[ 1373s] ip-192-168-56-157 finished "build onnxruntime.spec" at Fri Oct 30 08:47:31 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.28 openblas / x86_64

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[openblas.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/x86_64/failed/openblas.buildlog.txt)。首错：`raw/logs/x86_64/openblas.log:166`；前后最多各 40 行原文：[evidence/openblas_x86_64.txt](evidence/openblas_x86_64.txt)，原行范围 126–187。错误后不足 40 行是原日志已到 EOF，不补造行。

[   20s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/openblas@06403032632fcfd63f1353e20e7739110bbd877b`（full-log:1198）。Package path 精确导出匹配：raw/report_x86_64.html:2880 → raw/full-log.txt:5926。相关代码为 P11，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[openblas / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/x86_64/succeeded/openblas.buildlog.txt)。官方快照对应源码为 `7e5bd8aafc7212a0badd98d229a01afd9d37a1cf`（raw/reference/manifest.xml:676）。参照产物 `raw/reference/logs/x86_64/openblas.log:61769`，正常结束 `raw/reference/logs/x86_64/openblas.log:61793`：

[ 2342s] ip-192-168-56-157 finished "build openblas.spec" at Fri Oct 30 09:00:31 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.29 systemd / x86_64

阶段：**spec 解析/宏展开**（新增 %if 条件报错，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[systemd.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/x86_64/failed/systemd.buildlog.txt)。首错：`raw/logs/x86_64/systemd.log:286`；前后最多各 40 行原文：[evidence/systemd_x86_64.txt](evidence/systemd_x86_64.txt)，原行范围 246–292。错误后不足 40 行是原日志已到 EOF，不补造行。

[   43s] error: parse error in expression

287: [   43s] error: /home/abuild/rpmbuild/SOURCES/systemd.spec:323: bad %if condition

提交关系：本包源码就在 MODIFY 列表中，`platform/upstream/systemd@c2c7c9781027056dc92d71faf01cbd5bb7223297`（full-log:1200）。Package path 精确导出匹配：raw/report_x86_64.html:2872 → raw/full-log.txt:6176。相关代码为 P13，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[systemd / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/x86_64/succeeded/systemd.buildlog.txt)。官方快照对应源码为 `317f5070936f11bea121e1f9fa6c16492b520902`（raw/reference/manifest.xml:957）。参照产物 `raw/reference/logs/x86_64/systemd.log:9159`，正常结束 `raw/reference/logs/x86_64/systemd.log:9186`：

[  338s] ip-192-168-56-157 finished "build systemd.spec" at Fri Oct 30 08:56:50 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

### 2.3.30 yaca / x86_64

阶段：**spec 解析/宏展开**（生成 %build 脚本或展开 %configure 时失败，尚未实际 configure/编译/链接）。判定：**我们引起**。

本轮日志 URL：[yaca.log](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261111.052449/builddata/buildlogs/standard/x86_64/failed/yaca.buildlog.txt)。首错：`raw/logs/x86_64/yaca.log:267`；前后最多各 40 行原文：[evidence/yaca_x86_64.txt](evidence/yaca_x86_64.txt)，原行范围 227–284。错误后不足 40 行是原日志已到 EOF，不补造行。

[   59s] error: Too many levels of recursion in macro expansion. It is likely caused by recursive macro declaration.

提交关系：本包源码就在 MODIFY 列表中，`platform/core/security/yaca@d083800e7b2a00aac9c5f484484fc6b0b6aae236`（full-log:1162）。Package path 精确导出匹配：raw/report_x86_64.html:2848 → raw/full-log.txt:5533。相关代码为 P02，见第 4、5 节；因此不需要猜测间接依赖是谁的提交。

同 Base 官方参照日志：[yaca / x86_64](https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Unified-Dev/tizen-unified-dev_20261030.075930/builddata/buildlogs/standard/x86_64/succeeded/yaca.buildlog.txt)。官方快照对应源码为 `7d15808625be1517afbd37693e42cd7be0d4c464`（raw/reference/manifest.xml:296）。参照产物 `raw/reference/logs/x86_64/yaca.log:1349`，正常结束 `raw/reference/logs/x86_64/yaca.log:1369`：

[  216s] ip-192-168-56-157 finished "build yaca.spec" at Fri Oct 30 08:36:29 UTC 2026.

参照成功、本轮在提交涉及的宏处理处失败；不是“原本就失败”。未进行补丁回退构建。仓库 spec 行号与日志中的生成 spec 行号可能不同，后者保留在证据中，源码修改位置使用固定 SHA 的实际文件行号。

## 3. 依赖无法解析：按根源分组

完整分组及所有包名见 [dependency_groups.tsv](dependency_groups.tsv)；每个“包→根源”关系的具体路径见 [dependency_paths.tsv](dependency_paths.tsv)。后者逐边给出缺失能力、对应原始报表行号，以及官方 primary.xml 中提供者的原始行号，可复核所有计数，而不只看几个示例。

| 根源失败包 | aarch64 | armv7l | x86_64 | 合计（可重叠） |
| --- | --- | --- | --- | --- |
| hdf5 | 0 | 0 | 0 | 0 |
| lapack | 63 | 63 | 62 | 188 |
| libdatrie | 2 | 2 | 2 | 6 |
| libsolv | 3 | 3 | 4 | 10 |
| libtbb | 48 | 48 | 48 | 144 |
| lmdb | 0 | 0 | 0 | 0 |
| onnxruntime | 12 | 12 | 12 | 36 |
| openblas | 63 | 62 | 61 | 186 |
| systemd | 465 | 463 | 453 | 1381 |
| yaca | 10 | 10 | 10 | 30 |

计数方法：以各架构 Expansion error details 的每个包为节点；将其每条 “nothing provides X” 与同 Base 官方仓库、对应 arch/noarch 的 Provides 精确匹配，取得唯一源 RPM 包名；只有提供者也是本轮失败/Expansion error 包才建立依赖边，再沿边追踪到真实 failed/ 包。已逐项确认本数据中的缺失能力均可这样映射，没有多提供者歧义或未映射端点。图、原始行号和元数据路径保存在 raw/dependency_graph.json；JSON 是解析结果，不替代其指向的原始 HTML/XML。

根源归属共有 1981 条“包×架构×根源”关系，去重后为 1403 个包×架构实例、477 个包名；故本表各行之和大于 1403 是正常重叠，不是额外失败。source RPM 的包名通过 primary.xml 的 sourcerpm 映射，不通过相似名字猜测；它表示原本应该产出的包，不能据此声称修完所有根源后一定没有别的版本约束问题。

关键原文链示例（aarch64）：

- dbus → systemd：`pkgconfig(libsystemd)`，raw/report_aarch64.html:643；raw/reference/primary.xml:365863。

- glib-networking → dbus → systemd：`pkgconfig(dbus-1)`，raw/report_aarch64.html:625；raw/reference/primary.xml:133991；`pkgconfig(libsystemd)`，raw/report_aarch64.html:643；raw/reference/primary.xml:365863。

- libthai → libdatrie：`pkgconfig(datrie-0.2)`，raw/report_aarch64.html:1423；raw/reference/primary.xml:205682。

- nntrainer → openblas：`openblas-devel`，raw/report_aarch64.html:2407；raw/reference/primary.xml:290993。

systemd 提供 systemd-devel、pkgconfig(libsystemd)、pkgconfig(libudev) 等；它失败先挡住 dbus、udev 相关消费者，再扩大到 vconf、aul、各类 API。该链实际可达 aarch64 465、armv7l 463、x86_64 453 个实例（合计 1381）。hdf5、lmdb 虽真实失败，在这份报表记录的缺失依赖图中没有下游可达包，不能因为它们“重要”就杜撰连带数量。

**根源均在本轮 Unified；未发现应归给 Base 失败包的链。** 本轮 Base URL 指向官方命名快照 20261030.061217，不能把上一轮 QB 1224986 的 gcc/glibc/pam/tiff 失败套过来。官方 Base 元数据保存在 raw/base/primary.xml，并在图建立时核对；上述所有缺失能力的唯一提供者均落在本轮 Unified 失败/Expansion error 节点。

## 4. 对“我们引起”的失败给出候选修复

候选方案未应用，也未启动构建。目标是保留原包接口/业务行为，在 GCC+GNU ld、LLVM+GNU ld、LLVM+lld 三种项目配置下都能正确展开 spec 并使用适当的实际链接器。表中的“预期”不冒充三组合已通过；仍需以固定 Base 做构建、ABI 与运行测试。不得用“编译器是不是 clang”代替“链接器是不是 lld”。

### 4.1 R1：不要在 build_ldflags 未定义时自我赋值

本轮触发的原文位置如下（完整 SHA、逐行原文与 diff 见第 5 节）。这些包第一错误完全一致，但分别核对了各自提交：

| project | 提交 SHA | 源码位置 | 引入证据 |
| --- | --- | --- | --- |
| platform/core/security/yaca | d083800e7b2a00aac9c5f484484fc6b0b6aae236 | packaging/yaca.spec:23 | raw/commits/platform__core__security__yaca/tip.patch:25 |
| platform/upstream/hdf5 | 74d97764bde7620d89c8265b4681888537edbf4f | packaging/hdf5.spec:37 | raw/commits/platform__upstream__hdf5/tip.patch:25 |
| platform/upstream/lapack | 95bf6eb487e0e96215cd939078ddfa671c9658b0 | packaging/lapack.spec:16 | raw/commits/platform__upstream__lapack/tip.patch:25 |
| platform/upstream/lmdb | f2e6c5c8170922720c5602b0cd3b439fe7c9732b | packaging/lmdb.spec:6 | raw/commits/platform__upstream__lmdb/macro_ancestor.patch:25 |
| platform/upstream/onnxruntime | f9a0b7bfa6eb9ddd6d57e21abc47d997c3519906 | packaging/onnxruntime.spec:34 | raw/commits/platform__upstream__onnxruntime/tip.patch:25 |
| platform/upstream/openblas | 06403032632fcfd63f1353e20e7739110bbd877b | packaging/openblas.spec:126 | raw/commits/platform__upstream__openblas/tip.patch:25 |

典型原文：

    %global build_ldflags %(echo "%{build_ldflags}" | sed "s/-fuse-ld=lld[[:space:]]*//")

当项目没有定义 build_ldflags，RPM 保留未展开的字面宏引用；结果又被定义为同名宏内容，后续展开即递归。sed 不会因输入里没有 -fuse-ld=lld 而替你消除自引用。离线使用完全相同表达式，raw/macro_probes.txt 中 CASE undefined_self_reference 可复现同一错误；它使用本机 RPM 4.18.2，不能伪装成本轮 RPM 4.14.1.1 的回退重构。

**推荐最小修复：保持宏未定义状态，并仅在已定义时做原有过滤**。在上表列出的每个包自己的 spec 修改该一行，保留原宏名：

    %if 0%{?build_ldflags:1}
    %global build_ldflags %(echo "%{build_ldflags}" | sed "s/-fuse-ld=lld[[:space:]]*//")
    %endif

还应把过滤限定为完整的 -fuse-ld=lld 参数，并覆盖重复参数和混合 flags；上面展示的是根因修复结构，不声称原 sed 已处理所有引号/参数边界。不要无条件创建一个新的同名递归定义。

| 组合 | 预期效果/区分依据 |
| --- | --- |
| GCC + GNU ld | 宏缺失时不创建宏，恢复官方 spec 原来的缺省展开行为；不改变已有 GCC/ld 选择。 |
| LLVM + GNU ld | 宏存在则保留原有 flags，缺失也安全；不删除 -fuse-ld=bfd 等其他选择。 |
| LLVM + lld 项目 | 保持这些 spec 原有包级 GCC/gfortran 特例及去除 -fuse-ld=lld 的意图，消除宏递归；这只说明项目配置可兼容，不能宣称这些特例包已实际用 Clang+lld 构建。若要求每个包必须实际走 Clang+lld，还需独立修正其工具链/运行库选择并验证，不能用回退 GNU ld 冒充该组合通过。 |

副作用与备选：把 RHS 直接改为 %{?build_ldflags} 也能避免缺宏自引用，但会把“未定义”变为“定义为空”，可能改变后续存在性判断，故优先保留未定义状态。删除所有过滤行的方案更简单，却可能重新触发当初 GCC/gfortran+lld 的运行库搜索问题；本轮未获取该历史链接错误，不据提交说明就认定删掉一定安全。

需要补的验证：固定本轮 RPM/项目宏环境，分别测试缺宏、空宏、有/无 -fuse-ld=lld、-fuse-ld=bfd、重复项、含引号 flags；对六个实际失败包及 nntrainer 的 spec 展开做回归。随后在三种目标组合构建并核对共享库导出/SONAME、可执行程序行为。单独 %define _toolchain_override gcc 是声明，不是读取未知宏，不能把声明本身错误归类为“缺宏报错”。

lmdb 特别说明：`f2e6c5c8170922720c5602b0cd3b439fe7c9732b` 的 tip 只把 make 改为 CC="%{__cc}"（tip.patch:23；源码 lmdb.spec:66）。真正自引用在源码 :6，来自祖先 `0757be57a4cc62d0dc9eed36d0a2142e5c647c68`（raw/commits/platform__upstream__lmdb/macro_ancestor.patch:25）。官方参照 spec 原文在 raw/reference/sources/lmdb.spec，没有该自引用；不要为修当前递归而撤掉合法的 CC 传递。

### 4.2 R2：去掉不可靠的 RPM 函数宏依赖，按实际链接能力决定参数

| project | 提交 SHA | 新增条件源码位置 | diff 证据 |
| --- | --- | --- | --- |
| platform/upstream/libdatrie | 14cec97aeabadc01a87c1d24540f380cf2b60543 | packaging/libdatrie.spec:2 | raw/commits/platform__upstream__libdatrie/tip.patch:25 |
| platform/upstream/libsolv | 69c7a9e2518078b734804113b53c6970aeef143c | packaging/libsolv.spec:2 | raw/commits/platform__upstream__libsolv/tip.patch:25 |
| platform/upstream/systemd | c2c7c9781027056dc92d71faf01cbd5bb7223297 | packaging/systemd.spec:234 | raw/commits/platform__upstream__systemd/tip.patch:24 |
| platform/upstream/tbb | ed501a1aca4d877fa872f91b135a1fc7db895cdc | packaging/libtbb.spec:33 | raw/commits/platform__upstream__tbb/tip.patch:23 |

原文均直接调用 `%if %{toolchain_is clang}`。本轮日志的下一条错误是 bad %if condition：libdatrie/libsolv 的生成 spec:3、libtbb:34、systemd:323。源码对应 :2、:2、:33、:234，生成 spec 有插入/展开内容，不能混用两组行号。当前失败发生在 RPM 求值，尚未调用任何链接器，故不是 GNU ld 拒绝 --undefined-version 或 nostart-stop-gc。

**推荐方案**：在包自己的上述 spec 中去掉依赖 toolchain_is 的判断，把链接器相关处理放到 %build 中，以实际 CC/CXX、当前 LDFLAGS、目标 sysroot 所选出的链接器做能力检测。如果只需要读项目 flags，用 %{?build_ldflags}，并保留已有 LDFLAGS；libdatrie/libsolv 当前块还会同名自引用，不能只修外层条件而留下第二个问题。

libdatrie/libsolv：最好修正包内 version-script 能力探测，让测试对象实际定义脚本列出的符号，正式库继续使用正确的版本脚本。具体探测实现文件本任务未完整获取，不杜撰文件/行号；可落地的 spec 级方案是在上述文件的 %build 对实际链接命令探测 --undefined-version，仅在需要且支持时追加到 LDFLAGS，避免全包依赖 LLVM 项目的宏。较严格的源码探测修复作为后续优先方向，不能用提交说明代替已验证的源码根因。

libtbb：在 packaging/libtbb.spec:33–35 替换宏条件，使用实际链接能力检测；长期按该构建实际导出的符号维护版本表，减少全局放宽未定义版本符号的检查。--undefined-version 并不是 --allow-shlib-undefined；本轮没有任何证据表明 GNU ld 不支持前者，也不建议使用后者全局绕过真正未定义引用。

systemd：在 packaging/systemd.spec:234–236 替换宏条件。用实际 CC/CXX 的链接探测检测 -z nostart-stop-gc，支持时为本包保留该 flag；检测时要把“未知 -z 被警告后忽略”也当成不支持（只对探测命令使用 fatal-warnings 或检查诊断），不能只看退出码。应再用包含实际注册段和 __start_/__stop_ 引用的小夹具验证 --gc-sections 下的保留行为；若所用链接器无法保证该语义，应在实际注册段的链接脚本使用 KEEP 并验证，而非根据 compiler=clang 猜测。

| 组合 | 推荐方案预期 |
| --- | --- |
| GCC + GNU ld | 不求值不存在的 toolchain_is；不假设 build_ldflags 必然存在。按真实 GNU ld 能力处理选项，保持有效版本表和注册段行为。 |
| LLVM + GNU ld | 仍识别为实际 GNU ld 能力路径；不因驱动是 Clang 就按 lld 处理。 |
| LLVM + lld | 按 lld 实际能力启用所需参数/有效探测；保持符号版本、隐藏规则和注册段，而非以通过 configure 为唯一目标。 |

短期备选：在现有 %if 外嵌套 `%if 0%{?toolchain_is:1}` 存在性守卫，内层才调用该宏；同时修正可选 flags 读取。它能解除缺宏的即时阻断，但“Clang 等于 lld”的错误抽象仍在，不能作为满足三组合要求的最终方案，也不能把整个表达式前简单拼 0 当成存在性检查。

副作用/测试：宽松 --undefined-version 可能掩盖版本表拼写或条件导出错误；必须比较 GNU/lld 产物的版本节点、导出集合、可见性、rpm provides 和旧消费者链接/运行行为。systemd 还要比较注册表枚举和启动行为。对缺宏/有宏的 GCC、LLVM 项目配置分别展开 spec，再进行三组合构建；本任务没有执行这些构建。

### 4.3 建议顺序

1. 先修 systemd 的新增条件，验证注册段保留；它是 1381 个依赖无法解析实例的可达根源。
2. 同批修其余 9 个已失败包，尤其 libdatrie、libsolv、libtbb 及数值库链，避免仅处理 systemd 后仍停在其他根源。
3. 在重构前一并修 nntrainer、glib-networking、libthai、pulseaudio 的已确认静态宏缺陷；它们本轮尚被依赖挡住。
4. 再在固定 Base 下做三组合构建、ABI 与运行回归；若仍失败，按新的首错分析，不把后续问题继续套进宏问题。

## 5. 全部提交的预防性 diff 审查

逐提交状态、SHA、结论、代码原文和证据位置见 [commit_review.tsv](commit_review.tsv)。58 个 tip 均完整读取；lmdb 另读取祖先补丁和参照 spec。按“提交源码版本中的问题位置”计 14 处，归并为两种宏模式；按“指定 tip 新增”计 13 处。当前触发与潜在问题分别标明，不把 4 个尚未构建的包写成当前 failed。

| 编号 | project@sha | 位置/原文 | 本轮状态 |
| --- | --- | --- | --- |
| P01 | `platform/core/ml/nntrainer@5f2b64d558c1fa416ba12e0e6f11d138bbaba883` | packaging/nntrainer.spec:19 `%global build_ldflags %(echo "%{build_ldflags}" &#124; sed "s/-fuse-ld=lld[[:space:]]*//")` | 三架构 Expansion error，尚未触发此代码 |
| P02 | `platform/core/security/yaca@d083800e7b2a00aac9c5f484484fc6b0b6aae236` | packaging/yaca.spec:23 `%global build_ldflags %(echo "%{build_ldflags}" &#124; sed "s/-fuse-ld=lld[[:space:]]*//")` | 实际失败 |
| P03 | `platform/upstream/glib-networking@19815850770ffdf494e5577cd860813955c705db` | packaging/glib-networking.spec:3 `%if %{toolchain_is clang}`; packaging/glib-networking.spec:4 `%global build_ldflags %{build_ldflags} -Wl,--undefined-version` | 三架构 Expansion error，尚未触发此代码 |
| P04 | `platform/upstream/hdf5@74d97764bde7620d89c8265b4681888537edbf4f` | packaging/hdf5.spec:37 `%global build_ldflags %(echo "%{build_ldflags}" &#124; sed "s/-fuse-ld=lld[[:space:]]*//")` | 实际失败 |
| P05 | `platform/upstream/lapack@95bf6eb487e0e96215cd939078ddfa671c9658b0` | packaging/lapack.spec:16 `%global build_ldflags %(echo "%{build_ldflags}" &#124; sed "s/-fuse-ld=lld[[:space:]]*//")` | 实际失败 |
| P06 | `platform/upstream/libdatrie@14cec97aeabadc01a87c1d24540f380cf2b60543` | packaging/libdatrie.spec:2 `%if %{toolchain_is clang}`; packaging/libdatrie.spec:3 `%global build_ldflags %{build_ldflags} -Wl,--undefined-version` | 实际失败 |
| P07 | `platform/upstream/libsolv@69c7a9e2518078b734804113b53c6970aeef143c` | packaging/libsolv.spec:2 `%if %{toolchain_is clang}`; packaging/libsolv.spec:3 `%global build_ldflags %{build_ldflags} -Wl,--undefined-version` | 实际失败 |
| P08 | `platform/upstream/libthai@a93b4ed4ca8d33f85485da3a0ee3b2b175a9d807` | packaging/libthai.spec:2 `%if %{toolchain_is clang}`; packaging/libthai.spec:3 `%global build_ldflags %{build_ldflags} -Wl,--undefined-version` | 三架构 Expansion error，尚未触发此代码 |
| P09 | `platform/upstream/lmdb@f2e6c5c8170922720c5602b0cd3b439fe7c9732b` | packaging/lmdb.spec:6 `%global build_ldflags %(echo "%{build_ldflags}" &#124; sed "s/-fuse-ld=lld[[:space:]]*//")` | 实际失败 |
| P10 | `platform/upstream/onnxruntime@f9a0b7bfa6eb9ddd6d57e21abc47d997c3519906` | packaging/onnxruntime.spec:34 `%global build_ldflags %(echo "%{build_ldflags}" &#124; sed "s/-fuse-ld=lld[[:space:]]*//")` | 实际失败 |
| P11 | `platform/upstream/openblas@06403032632fcfd63f1353e20e7739110bbd877b` | packaging/openblas.spec:126 `%global build_ldflags %(echo "%{build_ldflags}" &#124; sed "s/-fuse-ld=lld[[:space:]]*//")` | 实际失败 |
| P12 | `platform/upstream/pulseaudio@4aadcc538e4abc3c30a1e1a332ee07cfba2ec0c7` | packaging/pulseaudio.spec:5 `%if %{toolchain_is clang}`; packaging/pulseaudio.spec:6 `%global build_ldflags %{build_ldflags} -Wl,--undefined-version` | 三架构 Expansion error，尚未触发此代码 |
| P13 | `platform/upstream/systemd@c2c7c9781027056dc92d71faf01cbd5bb7223297` | packaging/systemd.spec:234 `%if %{toolchain_is clang}` | 实际失败 |
| P14 | `platform/upstream/tbb@ed501a1aca4d877fa872f91b135a1fc7db895cdc` | packaging/libtbb.spec:33 `%if %{toolchain_is clang}` | 实际失败 |

### P01 nntrainer

`platform/core/ml/nntrainer@5f2b64d558c1fa416ba12e0e6f11d138bbaba883`。P01：build_ldflags 缺失时同名宏自引用；RPM 递归。 原始 diff 证据：`raw/commits/platform__core__ml__nntrainer/tip.patch:25`。

`raw/sources/platform__core__ml__nntrainer/packaging/nntrainer.spec:19`

    19: %global build_ldflags %(echo "%{build_ldflags}" | sed "s/-fuse-ld=lld[[:space:]]*//")

本轮三架构均在依赖解析停止，例如 raw/report_aarch64.html:2407。如果先修依赖而保留此块，GCC 缺宏配置仍会遇到同类宏错误；这是由代码和机制实验支持的预防性结论，不是本轮已经执行的失败。

### P02 yaca

`platform/core/security/yaca@d083800e7b2a00aac9c5f484484fc6b0b6aae236`。P02：build_ldflags 缺失时同名宏自引用；RPM 递归。 原始 diff 证据：`raw/commits/platform__core__security__yaca/tip.patch:25`。

`raw/sources/platform__core__security__yaca/packaging/yaca.spec:23`

    23: %global build_ldflags %(echo "%{build_ldflags}" | sed "s/-fuse-ld=lld[[:space:]]*//")

### P03 glib-networking

`platform/upstream/glib-networking@19815850770ffdf494e5577cd860813955c705db`。P03：未保证存在的 toolchain_is 用于 RPM %if；缺宏时解析失败。 同块还假设 build_ldflags 已定义。 原始 diff 证据：`raw/commits/platform__upstream__glib-networking/tip.patch:27`。

`raw/sources/platform__upstream__glib-networking/packaging/glib-networking.spec:3`

    3: %if %{toolchain_is clang}

`raw/sources/platform__upstream__glib-networking/packaging/glib-networking.spec:4`

    4: %global build_ldflags %{build_ldflags} -Wl,--undefined-version

本轮三架构均在依赖解析停止，例如 raw/report_aarch64.html:625。如果先修依赖而保留此块，GCC 缺宏配置仍会遇到同类宏错误；这是由代码和机制实验支持的预防性结论，不是本轮已经执行的失败。

同一个块同时依赖 toolchain_is 与 build_ldflags；按一个兼容性问题计数，修复需覆盖两者。仅“加上条件判断”但仍调用不存在的函数宏不成立。

### P04 hdf5

`platform/upstream/hdf5@74d97764bde7620d89c8265b4681888537edbf4f`。P04：build_ldflags 缺失时同名宏自引用；RPM 递归。 原始 diff 证据：`raw/commits/platform__upstream__hdf5/tip.patch:25`。

`raw/sources/platform__upstream__hdf5/packaging/hdf5.spec:37`

    37: %global build_ldflags %(echo "%{build_ldflags}" | sed "s/-fuse-ld=lld[[:space:]]*//")

### P05 lapack

`platform/upstream/lapack@95bf6eb487e0e96215cd939078ddfa671c9658b0`。P05：build_ldflags 缺失时同名宏自引用；RPM 递归。 原始 diff 证据：`raw/commits/platform__upstream__lapack/tip.patch:25`。

`raw/sources/platform__upstream__lapack/packaging/lapack.spec:16`

    16: %global build_ldflags %(echo "%{build_ldflags}" | sed "s/-fuse-ld=lld[[:space:]]*//")

### P06 libdatrie

`platform/upstream/libdatrie@14cec97aeabadc01a87c1d24540f380cf2b60543`。P06：未保证存在的 toolchain_is 用于 RPM %if；缺宏时解析失败。 同块还假设 build_ldflags 已定义。 原始 diff 证据：`raw/commits/platform__upstream__libdatrie/tip.patch:25`。

`raw/sources/platform__upstream__libdatrie/packaging/libdatrie.spec:2`

    2: %if %{toolchain_is clang}

`raw/sources/platform__upstream__libdatrie/packaging/libdatrie.spec:3`

    3: %global build_ldflags %{build_ldflags} -Wl,--undefined-version

同一个块同时依赖 toolchain_is 与 build_ldflags；按一个兼容性问题计数，修复需覆盖两者。仅“加上条件判断”但仍调用不存在的函数宏不成立。

### P07 libsolv

`platform/upstream/libsolv@69c7a9e2518078b734804113b53c6970aeef143c`。P07：未保证存在的 toolchain_is 用于 RPM %if；缺宏时解析失败。 同块还假设 build_ldflags 已定义。 原始 diff 证据：`raw/commits/platform__upstream__libsolv/tip.patch:25`。

`raw/sources/platform__upstream__libsolv/packaging/libsolv.spec:2`

    2: %if %{toolchain_is clang}

`raw/sources/platform__upstream__libsolv/packaging/libsolv.spec:3`

    3: %global build_ldflags %{build_ldflags} -Wl,--undefined-version

同一个块同时依赖 toolchain_is 与 build_ldflags；按一个兼容性问题计数，修复需覆盖两者。仅“加上条件判断”但仍调用不存在的函数宏不成立。

### P08 libthai

`platform/upstream/libthai@a93b4ed4ca8d33f85485da3a0ee3b2b175a9d807`。P08：未保证存在的 toolchain_is 用于 RPM %if；缺宏时解析失败。 同块还假设 build_ldflags 已定义。 原始 diff 证据：`raw/commits/platform__upstream__libthai/tip.patch:25`。

`raw/sources/platform__upstream__libthai/packaging/libthai.spec:2`

    2: %if %{toolchain_is clang}

`raw/sources/platform__upstream__libthai/packaging/libthai.spec:3`

    3: %global build_ldflags %{build_ldflags} -Wl,--undefined-version

本轮三架构均在依赖解析停止，例如 raw/report_aarch64.html:1423。如果先修依赖而保留此块，GCC 缺宏配置仍会遇到同类宏错误；这是由代码和机制实验支持的预防性结论，不是本轮已经执行的失败。

同一个块同时依赖 toolchain_is 与 build_ldflags；按一个兼容性问题计数，修复需覆盖两者。仅“加上条件判断”但仍调用不存在的函数宏不成立。

### P09 lmdb

`platform/upstream/lmdb@f2e6c5c8170922720c5602b0cd3b439fe7c9732b`。P09：build_ldflags 缺失时同名宏自引用；来自祖先 0757be57，非 tip 的 CC 修改。 原始 diff 证据：`raw/commits/platform__upstream__lmdb/macro_ancestor.patch:25`。

`raw/sources/platform__upstream__lmdb/packaging/lmdb.spec:6`

    6: %global build_ldflags %(echo "%{build_ldflags}" | sed "s/-fuse-ld=lld[[:space:]]*//")

指定 tip 中 CC 的修改本身未发现本检查范围问题；此项来自已核实的祖先宏行，不计为 tip 新增。

### P10 onnxruntime

`platform/upstream/onnxruntime@f9a0b7bfa6eb9ddd6d57e21abc47d997c3519906`。P10：build_ldflags 缺失时同名宏自引用；RPM 递归。 原始 diff 证据：`raw/commits/platform__upstream__onnxruntime/tip.patch:25`。

`raw/sources/platform__upstream__onnxruntime/packaging/onnxruntime.spec:34`

    34: %global build_ldflags %(echo "%{build_ldflags}" | sed "s/-fuse-ld=lld[[:space:]]*//")

### P11 openblas

`platform/upstream/openblas@06403032632fcfd63f1353e20e7739110bbd877b`。P11：build_ldflags 缺失时同名宏自引用；RPM 递归。 原始 diff 证据：`raw/commits/platform__upstream__openblas/tip.patch:25`。

`raw/sources/platform__upstream__openblas/packaging/openblas.spec:126`

    126: %global build_ldflags %(echo "%{build_ldflags}" | sed "s/-fuse-ld=lld[[:space:]]*//")

### P12 pulseaudio

`platform/upstream/pulseaudio@4aadcc538e4abc3c30a1e1a332ee07cfba2ec0c7`。P12：未保证存在的 toolchain_is 用于 RPM %if；缺宏时解析失败。 同块还假设 build_ldflags 已定义。 原始 diff 证据：`raw/commits/platform__upstream__pulseaudio/tip.patch:24`。

`raw/sources/platform__upstream__pulseaudio/packaging/pulseaudio.spec:5`

    5: %if %{toolchain_is clang}

`raw/sources/platform__upstream__pulseaudio/packaging/pulseaudio.spec:6`

    6: %global build_ldflags %{build_ldflags} -Wl,--undefined-version

本轮三架构均在依赖解析停止，例如 raw/report_aarch64.html:577。如果先修依赖而保留此块，GCC 缺宏配置仍会遇到同类宏错误；这是由代码和机制实验支持的预防性结论，不是本轮已经执行的失败。

同一个块同时依赖 toolchain_is 与 build_ldflags；按一个兼容性问题计数，修复需覆盖两者。仅“加上条件判断”但仍调用不存在的函数宏不成立。

### P13 systemd

`platform/upstream/systemd@c2c7c9781027056dc92d71faf01cbd5bb7223297`。P13：未保证存在的 toolchain_is 用于 RPM %if；缺宏时解析失败。 原始 diff 证据：`raw/commits/platform__upstream__systemd/tip.patch:24`。

`raw/sources/platform__upstream__systemd/packaging/systemd.spec:234`

    234: %if %{toolchain_is clang}

### P14 tbb

`platform/upstream/tbb@ed501a1aca4d877fa872f91b135a1fc7db895cdc`。P14：未保证存在的 toolchain_is 用于 RPM %if；缺宏时解析失败。 原始 diff 证据：`raw/commits/platform__upstream__tbb/tip.patch:23`。

`raw/sources/platform__upstream__tbb/packaging/libtbb.spec:33`

    33: %if %{toolchain_is clang}

### 5.1 未发现确定兼容缺陷的其余提交（44 项）

“未发现”只限本次编译器/链接器可移植性 diff 检查，不代表行为、ABI 或三组合构建已经验证；特别是本轮因依赖未构建的包。

| project@sha | 审查结论 | 原始 diff 证据 |
| --- | --- | --- |
| `platform/core/api/base-utils@4dd3ec903f770b13af13d0be120d73b6b2006ca7` | 未发现；新增 icu-uc 的显式链接与 BuildRequires。 | `raw/commits/platform__core__api__base-utils/tip.patch:29` |
| `platform/core/api/diagnostics@77394973fa8001330d3fdcd6fa90832092093451` | 未发现；给 libbugreport 补已计算的 pkg-config 依赖。 | `raw/commits/platform__core__api__diagnostics/tip.patch:28` |
| `platform/core/api/mediademuxer@d1d01f617db9f1251df88ec182d5b095cc2dfe02` | 未发现；显式链接通用数学库 m。 | `raw/commits/platform__core__api__mediademuxer/tip.patch:30` |
| `platform/core/api/mediatransporter@c5e8e22c3ec4e817b4de182fff76fd1cb29e6ec2` | 未发现；补 gstreamer-app-1.0、gio-2.0 的直接依赖。 | `raw/commits/platform__core__api__mediatransporter/tip.patch:33` |
| `platform/core/api/screen-mirroring@92f76d864d0b00339d6e859cda4d0d6b7e603db3` | 未发现；补 gstreamer-rtsp-1.0。 | `raw/commits/platform__core__api__screen-mirroring/tip.patch:33` |
| `platform/core/api/vine@da77c1ce20744f14338f5f6cede523a15cb88a64` | 未发现；给 logger 目标补直接链接依赖。 | `raw/commits/platform__core__api__vine/tip.patch:28` |
| `platform/core/api/webrtc@275e937739d52f61151b39ff5b7725cf1c3679bf` | 未发现；补 gstreamer-sdp/rtp 直接依赖。 | `raw/commits/platform__core__api__webrtc/tip.patch:34` |
| `platform/core/appfw/app-installers@ec893cbb6db80bac8f039cc4d65c0f8127d216d8` | 未发现；追加 gum-common 显式依赖。 | `raw/commits/platform__core__appfw__app-installers/tip.patch:27` |
| `platform/core/appfw/appcore-watch@e2ac46c6864eec119cad678c9810b22562974043` | 未发现；追加 icu-uc 直接依赖。 | `raw/commits/platform__core__appfw__appcore-watch/tip.patch:33` |
| `platform/core/appfw/pkgmgr-info@56bd624f5d4e5522f9e98891b5d542046a000b64` | 未发现；给 parser 目标补 libtzplatform-config。 | `raw/commits/platform__core__appfw__pkgmgr-info/tip.patch:33` |
| `platform/core/appfw/united-service@63820bd90af3b8209e6d654af52cac86129de236` | 未发现；补 GIO 的构建与链接依赖。 | `raw/commits/platform__core__appfw__united-service/tip.patch:35` |
| `platform/core/context/context-common@4502ff6c2f4e60360adf860cacab2ba4c7ebf7ad` | 未发现；把错误的 LIB_PKG_LDFLAGS 改为 PKG_SERVER_LDFLAGS。 | `raw/commits/platform__core__context__context-common/tip.patch:29` |
| `platform/core/multimedia/mmsvc-player@ef657131721f949de5948b9a9459fbaa1be24ccd` | 未发现；补 muse-core 依赖。 | `raw/commits/platform__core__multimedia__mmsvc-player/tip.patch:32` |
| `platform/core/multimedia/resource-manager@4c3163896209687438b60fa4570d166ae29e6669` | 未发现；把 configure/cmake 放入 %build，以使用构建环境。 | `raw/commits/platform__core__multimedia__resource-manager/tip.patch:24` |
| `platform/core/security/askuser@e945ac0eef00380b67ed5741ccf8cd3fe0d05c54` | 未发现；补 cynara-uid 依赖。 | `raw/commits/platform__core__security__askuser/tip.patch:28` |
| `platform/core/system/argos_watchdog@d927c51b6d9e815fd1478783a3f32ecd77ea84cc` | 未发现；补 gio-2.0 依赖。 | `raw/commits/platform__core__system__argos_watchdog/tip.patch:29` |
| `platform/core/system/deviced@ef3e0517b409af54cdbb9b93f9c6e1371f844f7a` | 未发现；测试库补 dlog 依赖。 | `raw/commits/platform__core__system__deviced/tip.patch:27` |
| `platform/core/system/isu@4c6ebc7cc587f39dd8a4fb5d74ef12822f56479c` | 未发现；补依赖列表、archive、mount 直接链接。 | `raw/commits/platform__core__system__isu/tip.patch:28` |
| `platform/core/telephony/phonenumber-utils@1998016101818ac1b7301f4c6e41bb7dfd8cc4ff` | 未发现已证实缺陷；删除 --copy-dt-needed-entries；GNU 链接/行为仍需验证，见观察。 | `raw/commits/platform__core__telephony__phonenumber-utils/tip.patch:22` |
| `platform/core/uifw/aurum@88ed4b7736ca18bace39cf33226d355d9f6274f3` | 未发现；对已有 double->int 窄化做标准 C++ 显式转换，不屏蔽错误。 | `raw/commits/platform__core__uifw__aurum/tip.patch:24` |
| `platform/core/uifw/dali-adaptor@7eb414dfd3098c670dfb3395a11bf9310abfccab` | 未发现；Wayland 路径补 tizen-extension-client 依赖。 | `raw/commits/platform__core__uifw__dali-adaptor/tip.patch:30` |
| `platform/core/uifw/stt@5c27e782ea5fa70b8e00d2ce7d6830b3785a1e2b` | 未发现；显式链接数学库 m。 | `raw/commits/platform__core__uifw__stt/tip.patch:29` |
| `platform/core/uifw/voice-control-elm@b1adc1b9a2b98c7c126b3c92e936f8b7ca7275e4` | 未发现；补 tzplatform-config/cynara-creds-self。 | `raw/commits/platform__core__uifw__voice-control-elm/tip.patch:29` |
| `platform/core/uifw/wayland-extension@148b8177667fb486c3fa9fbf2c69b60b9a9dbf09` | 未发现专属选项问题；添加 screen->shell 显式链接并调整安装顺序，双向符号行为未运行验证。 | `raw/commits/platform__core__uifw__wayland-extension/tip.patch:32` |
| `platform/framework/web/wrtjs@3085429e72a7118f2a2baac394d589f73ae576d2` | 未发现；取 CC/CXX，未设置时回退 gcc/g++，编译和链接均同步。 | `raw/commits/platform__framework__web__wrtjs/tip.patch:21` |
| `platform/hal/api/bluetooth@f93c227d9d9b776e822d3498eac9dea969872d84` | 未发现；cmake 移入 %build。 | `raw/commits/platform__hal__api__bluetooth/tip.patch:24` |
| `platform/hal/api/common@aa0b5a29c148c091c8d64f2f0405025976af1469` | 未发现未保护的专属编译选项；-Wno-c99-designator 有 CMAKE_CXX_COMPILER_ID 条件，属于编译器判断；其余为测试源码修正。 | `raw/commits/platform__hal__api__common/tip.patch:31` |
| `platform/hal/api/location@7b74a36d216bb416304105d450cae31e46d54164` | 未发现；cmake 移入 %build。 | `raw/commits/platform__hal__api__location/tip.patch:24` |
| `platform/hal/api/nfc@f7f34573e75bcbe43b630075bc21c31c1a999443` | 未发现；cmake 移入 %build。 | `raw/commits/platform__hal__api__nfc/tip.patch:24` |
| `platform/hal/api/power@c59a5387316949fbbafa4d83a167b676f80e485b` | 未发现；cmake 移入 %build。 | `raw/commits/platform__hal__api__power/tip.patch:24` |
| `platform/hal/api/radio@ab39c4c0135e7f6ea264e0f787850c9e579cb810` | 未发现；cmake 移入 %build。 | `raw/commits/platform__hal__api__radio/tip.patch:24` |
| `platform/hal/api/tbm@7839deb8082fdebdbb5176d8e4b9aeba5ab31f2a` | 未发现；cmake 移入 %build。 | `raw/commits/platform__hal__api__tbm/tip.patch:24` |
| `platform/hal/api/tdm@bd81e3b1c187268acc9b4a82afe438291ea25724` | 未发现；cmake 移入 %build。 | `raw/commits/platform__hal__api__tdm/tip.patch:24` |
| `platform/hal/api/wifi@16e91eaec1e9f9c993de0ce8f5ed12d553446a9a` | 未发现；cmake 移入 %build。 | `raw/commits/platform__hal__api__wifi/tip.patch:24` |
| `platform/hal/backend/rootstrap@d96d88a218efe3e979e1d467a85bea542b012a05` | 未发现专属开关；修正零化动态符号的绑定类别并覆盖 TLS，运行行为未验证。 | `raw/commits/platform__hal__backend__rootstrap/tip.patch:31` |
| `platform/upstream/dbus@39faf92ef87cc4e27d7cac2958aa90aed3c96363` | 未发现；显式启用已有 version-script 配置功能。 | `raw/commits/platform__upstream__dbus/tip.patch:31` |
| `platform/upstream/json-glib@5e8f3e28c9e9e49da7a1b86ad3224f18ad3d3889` | 未发现；用 cc.has_link_argument 判断实际链接能力，缺 --default-symver 时使用版本脚本。 | `raw/commits/platform__upstream__json-glib/tip.patch:32` |
| `platform/upstream/libphonenumber@a627e8be849cdc64b7ef1ddb38c7fa6882f34536` | 未发现；删除 --copy-dt-needed-entries 的同时补 protobuf-lite/Abseil 显式依赖，仍须运行验证。 | `raw/commits/platform__upstream__libphonenumber/tip.patch:36` |
| `platform/upstream/libzint@938bc5918fc4978ba415bdef8e6f814d4840a4a4` | 未发现；显式链接 png16。 | `raw/commits/platform__upstream__libzint/tip.patch:26` |
| `platform/upstream/libzypp@1958a95150532b023b485910126d8610e1be8621` | 未发现；显式链接 rpmio。 | `raw/commits/platform__upstream__libzypp/tip.patch:27` |
| `platform/upstream/ne10@2155d56c77a419a0216b748fdee3fd1397298a41` | 未发现本 tip 的确定兼容缺陷；新 notext 在已有 _toolchain 可选块内，编译器/链接器混同的语义限制见观察。 | `raw/commits/platform__upstream__ne10/tip.patch:24` |
| `platform/upstream/Open3D@6c275dd4f6ba40bdd53038030a1d8d86dc01cc2c` | 未发现；系统 curl 分支显式链接 OpenSSL::Crypto。 | `raw/commits/platform__upstream__Open3D/tip.patch:29` |
| `platform/upstream/tolua++@0b71f1cb56eb44e6539a75cd0bef13fb33a07d5c` | 未发现；使用标准 RPM __cc，%build 和 %install 一致传入。 | `raw/commits/platform__upstream__tolua++/tip.patch:23` |
| `profile/iot/apps/native/boot-animation-dali@0b61f378566138bb154f2cf1597d7a1f59bf442f` | 未发现；GCC 专属 -Wmaybe-uninitialized 仅在 GNU 编译器下添加；删除仅初始化的私有字段。 | `raw/commits/profile__iot__apps__native__boot-animation-dali/tip.patch:26` |

几个容易误报的点：%define _toolchain_override gcc 是定义，不等于读取未定义宏；__cc 是 RPM 的标准编译器宏，不能把 lmdb/tolua++ 使用它直接判成 LLVM 私有宏。hal/api/common 的 CMAKE_CXX_COMPILER_ID 条件保护的是编译器诊断开关，属于恰当的编译器判断；json-glib 用实际 has_link_argument 探测链接能力，属于本要求希望采用的方式。ne10 的新增 notext 位于已有 %{?_toolchain: ...} 可选块中，本轮 aarch64/armv7l 成功，不能忽略外层块而套用裸 %if 报错结论；但它仍用 Clang 暗示 lld 的语义限制见最后观察。

### 5.2 交付和验证范围

30 份 evidence 均保留首错及前后最多各 40 行，不足处只因 EOF；每份小于 30 KB。analysis.md 小于 300 KB。全部 deliver 文件为 UTF-8 .md/.txt/.tsv，没有原始压缩包、脚本或 raw 日志。依赖原始 HTML、源码/补丁和 metadata 的获取校验清单保存在 raw。

尚未获取：完整运行时 RPM --showrc/项目宏表、独立 excluded/blocked 统计、修复后实际构建及运行结果。已尝试读取 builddata 与各架构目录；builddata_index.html:5–8 只列 buildlogs/images/manifest/profiling_reports，各架构 summary.xml 不提供额外计数，因此未编造。实际失败、输入 SHA、参考成功、第一错误及依赖链均已取得可定位证据。

## 观察（未验证）

- 本轮 macro 自引用与 bad %if 的归因由提交源码、日志和同 Base 官方成功共同支持；完整运行时宏定义表未导出，因此不声称已追踪 RPM 内部每一次展开。离线 rpm --eval 使用不同版本，仅验证机制。
- phonenumber-utils 删除 --copy-dt-needed-entries 后本轮未能进入构建；没有证据证明 GNU ld 仍然需要它，也没有证据证明所有传递依赖已补齐。应检查真实链接命令与直接依赖，不可只凭提交说明“links correctly”判通过。libphonenumber 则同时补了显式 protobuf-lite/Abseil 依赖，但运行等价仍未测试。
- ne10 用 compiler=clang 作为 notext 条件，并不能代表实际链接器；GNU ld/lld 的当前选项能力与原来配置可能不同。未发现本轮因此失败；后续宜按实际链接器能力和 text relocation 政策验证，而不扩大为全局放宽。
- wayland-extension 的 screen/shell 双向符号关系、rootstrap 的 TLS/动态符号改写、aurum 的浮点范围/窄化行为、boot-animation 的布局变化和全部新增直接依赖的 DT_NEEDED 变化均未做运行回归；静态“未发现”不等于行为不变。
- 项目级 LLVM+lld 与包级 GCC/gfortran 特例不是同一个验证口径。保留原有 override 的宏修复不能用来宣称特例包已真正使用 Clang+lld；如果要求无例外三组合，必须另外完成对应编译/链接及运行测试。
- python3-pycurl 的公开日志缺项与同名 spec 的关系已通过两份成功日志观察到，但发布器是否覆盖、跳过或以 spec 名去重，内部实现未审查。
- 依赖图可证明这些根源是当前阻断路径；修复根源后是否还会暴露新的源码/版本约束错误未验证，不承诺一次修完全部包通过。
