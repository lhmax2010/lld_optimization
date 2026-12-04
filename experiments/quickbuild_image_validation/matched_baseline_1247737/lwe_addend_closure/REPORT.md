# LWE common-impl：1,180 项 RELR addend 差异收敛

**结论：这 1,180 项是节内 offset 归一化误报；在可验证的字符串值和指针别名语义下，未发现实际重定位错误。静态 addend 专项 PASS；真机 loader/业务功能仍为 NOT_TESTED。** 本轮没有下载镜像、重新编译、启动 QuickBuild、修改 LLVM 或连接设备。

## 证据身份与边界

对象为 headed ARMv7l 镜像的 `lightweight-web-engine-profile_common-1.6.0-1` 中 `/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so`。匹配 Parent Baseline ELF SHA-256 为 `82fc3cd6ba1f7b2dbf40b35fba072b61a4a6734039dc1f663ae5fd5121aec391`，Guarded RELR ELF 为 `9a0a2097a62f4b167fbb35d29b25c4c1565e9315f50d1d100e33024aca2998cd`。两张镜像的 LWE 源码 VCS、包 NEVR 均相同；Base LLVM 提交不同。复用本地保存的两份 ELF、Baseline debuginfo（`.gnu_debuglink` CRC32 `1abae3a6` 验证通过）、[原配对结果](../matched-focus-relocation-semantics.json)和 [Phase 2D LWE 包级实验](../../../relr_expansion/lwe/REPORT.md)。后者的源码版本是 **1.5.11**，仅支持验证方法，不作为本镜像 1.6.0 的同版本 A/B 证据。

## 分类与批量复核

| 检查 | 实际结果 |
|---|---:|
| Baseline 普通 `R_ARM_RELATIVE` / Candidate 解码 RELR 目标 | 156,948 / 156,948 |
| 按目标节和节内偏移配对 | 156,948/156,948 相同；无增减 |
| 旧算法判为 addend 未匹配 | 1,180 |
| 目标位于 `.data.rel.ro` / `.data` | 1,050 / 130 |
| addend 指向节 | 1,180 项均为 `.rodata → .rodata` |
| 指向的 NUL 结尾字节串 | 1,180/1,180 完全相同 |
| 所有指向 `.rodata` 的相对重定位 | 4,568/4,568 字符串相同，缺失 NUL 0 |
| `.rodata` 指针目标身份 | 两侧各 4,462 个唯一地址；一对多/多对一均 0 |
| 重定位解析器错误/重复/越界 | 两侧均 0 |

代表性样本：`.data+12` 的 addend 从 `.rodata+175922` 变为 `+176958`，两者都指向 `Missing semicolon at the end of @charset rule`；`.data.rel.ro+1504` 从 `+173522` 变为 `+174558`，两者都指向 `blurFunction`。这些是同一目标位置、同一字符串内容的地址重排，不能以原始 addend 数值或 `.rodata` offset 相等作为正确性条件。逐项数据在 [shifted-addends.csv](shifted-addends.csv)，记录了目标/指针 offset、字符串长度及 SHA-256、可由 debuginfo 定位的对象符号；425 项有可核验的 Baseline `OBJECT` 包含符号，其余符号归属标 `UNKNOWN`，不影响上述目标和字符串验证。

两侧 `.rodata` 都是 **ALLOC | MERGE | STRINGS**（flags `0x32`）、大小同为 578,464 B，但内容 SHA-256 不同。按 NUL 分段各有 27,322 段；两侧各 323 个不匹配段**全部**含构建目录标记，Baseline 为 `build_20988931`，Candidate 为 `build_19401890`。仅归一化该构建标记后，整个 `.rodata` NUL 分段**多重集相同**，虽然串的排列顺序仍不同。该证据同时表明存在构建路径输入漂移和可合并字符串的布局漂移；在缺少这两次完整链接 rsp/map/对象身份配对的情况下，**字符串排列变化的底层触发因素为 UNKNOWN**，不把它单独归因于 RELR 选项。

旧比较器使用 `(目标节, 目标节内 offset, addend 所在节, addend 节内 offset)`。这一规范化对普通不可合并对象适用，但对 `SHF_MERGE | SHF_STRINGS` 字符串不足：相同字符串可在 `.rodata` 中换位。本次以目标位置、NUL 字符串内容及 4,462 个地址的一一映射补充判断。保存的独立 GNU `readelf -Wr` 复核中，Candidate 的 RELR 解码 offset 与分析器一致；非相对重定位语义比较也为 True。原本的 1,180 项 `NOT_VERIFIED` 可以收敛为**这一个字符串 addend 类别的静态 PASS**。

## 准入与剩余限制

**未发现这 1,180 项的实际重定位语义错误；RELR 真机探索性 A/B 的静态准入阻断可解除。** 这不是 LWE 业务或产品级 No-Regression PASS。镜像 1.6.0 尚无本轮真机 loader、页面渲染、JS、网络、媒体、插件和异常路径结果；先执行同镜像身份的 loader/`dlopen` 与业务功能门禁，失败立即停止。独立的 1.5.11 QEMU smoke test 不能替代这些设备门禁。设备部署仍需单独授权；本轮没有设备操作。

| 判定 | 状态 |
|---|---|
| 1,180 项 addend 差异分类 | PASS：全部归于可合并字符串 offset 变化 |
| 目标、字符串与指针别名语义 | PASS：无丢失、内容差异或别名分裂 |
| 具体导致字符串重排的链接输入 | UNKNOWN |
| 当前 1.6.0 真机 loader/业务功能 | NOT_TESTED |
| 真机探索性 A/B 静态准入 | PASS；附 loader/业务门禁 |
| 正式产品推广 | BLOCKED：待设备功能、性能、内存与稳定性验证 |

复核：`python3 -B experiments/quickbuild_image_validation/matched_baseline_1247737/lwe_addend_closure/analyze.py`。脚本只读取已保存 ELF/debuginfo，并生成 [classification.json](classification.json) 与逐项 CSV；源 ELF 和 debuginfo 继续保留在原实验 workspace，不复制到公开仓库。
