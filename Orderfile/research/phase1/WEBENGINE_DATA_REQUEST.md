# 下游布局证据请求

> 公开归档版。证据范围见[归档说明](../../PUBLIC_ARCHIVE.md)。

对任何新目标，优先取得经授权的同一次构建材料。

1. 源码和工具链 revision、目标 ABI、编译和展开链接命令、配置和版本脚本。
2. 同 Build ID 的 ELF/调试信息、Map、GC/ICF 日志、ThinLTO 后端对象及符号映射。
3. 训练与留出场景、profile 版本和 SHA256、profile 生命周期、启动阶段 marker。
4. 若评估实机，另行锁定设备、部署件、运行权限、退回基线和功能 oracle。

产品和设备细节留在受控档案。 [Validator 契约](ORDERFILE_VALIDATOR_SPEC.md) · [未决项](OPEN_ISSUES.md)
