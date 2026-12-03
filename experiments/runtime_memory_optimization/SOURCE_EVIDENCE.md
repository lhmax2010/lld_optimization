# LLD 22.1.8 源码依据

本目录 `source/` 是已存 Tizen LLVM git 修订 `2c661e1c3976c8108987e05049af5cafd665a18d` 的只读 blob 快照；它不证明远端当前分支 head，也不能证明二进制和该修订逐文件相同。对应构建根中的 native LLD 实测版本为 22.1.8，哈希见先前 `experiments/bp_compression_sort/REPORT.md`。

- `lld__ELF__Options.td` / `Driver.cpp:1368–1375`：原生 `-Bsymbolic-non-weak-functions` 可选，默认不启用。只适合经过 interposition/消费者审查的目标级实验；导出集合可能相同，绑定语义仍会变。
- `Driver.cpp:3427–3437`：`maxPageSize` 是最大 ABI 页尺寸，`commonPageSize` 用于常见运行页；`Arch/ARM.cpp` 默认最大 64 KiB。镜像中 64 KiB `p_align` 不能直接算 16 个 4 KiB 物理页。恢复 4 KiB 发行版 LDFLAGS 要先确认目标内核兼容性与 ABI 需求；不是普遍的 PSS 优化开关。
- `Writer.cpp:2532–2585,2676,2978–2989`：PT_LOAD 页边界和偏移布局由最大页尺寸、segment 权限/选项决定。仅修改 p_align 不会直接删除已触达的物理页。
- `Driver.cpp:1556` 与 `Writer.cpp:2409`：rosegment 默认分离只读与可执行 LOAD；`--no-rosegment` 可合并 RO/RX，但会损失安全分段/权限粒度，故排除。
- `-z relro` 在 `Driver.cpp` 默认启用、既有镜像广泛使用。减少 RELRO/COW 不能以取消 RELRO 为代价。`-z now` 影响 GOT 写时机与安全属性；不以降低 BIND_NOW 换内存。
- `SyntheticSections.cpp` 的 ARM EXIDX 合并以及 `Driver.cpp` 的默认设置已被两轮 REVIEW 核查，不作为新优化。
- RELR 已作为既有项目实施；本轮用其真机结果校准“文件元数据页减少”与“脏目标页不变”的差别，不重新立项 RELR。

新 Writer 级 COW 聚类要维持输入节完整、重定位语义、TLS/COMDAT、ARM branch thunks、异常展开、RELRO 尾部与段权限；现有节级上界不支持直接开发此补丁。成熟原生参数优先于源码改动。
