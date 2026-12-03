# 公开归档范围

- `Tizen_LLVM_Orderfile_Design_CN*.md` 保留三版设计的公开技术内容。
- `evidence/source-provenance/` 收录 LLVM 上游 tarball、tag 文件和核验回执。
- `research/phase1/` 收录静态调研、评审决策、算法矩阵、Validator 契约和实验计划。产品、内部构建配置和板上采样相关段落仅保留公开方法。
- `research/phase2/` 收录 Validator v0 实现与回归脚本、合成 LLVM/LLD 夹具、选定 Map、对照结果和历史哈希。公开扩展验收脚本省略了受控的下游列表案例。
- `research/phase3/` 收录 FFmpeg ARMv7l 主机实验报告、冻结的开关与输入哈希、模拟与静态指标、实验脚本和逐次结果哈希。原始 ELF、原始 profile、完整产品数据及未授权源码由受控档案保管。

## 证据与校验

报告中指向本说明的旧证据链接表示原件需要单独授权。具备公开源码的链接继续指向上游固定版本。机器专属路径以 `/review-inputs/` 表示。命令、历史 manifest 和录得的 hash 描述原始实验，归档中路径替换后的文本应使用独立的公开归档清单核验。受控二进制及输入对象只保留身份摘要。

从仓库根运行 `cd Orderfile && sha256sum -c ARCHIVE_FILES.sha256` 可校验本公开副本。清单同时列出已归档的具体文件。Validator 用法见[工具说明](research/phase2/validator/README.md)。历史 PoC 和 FFmpeg 重链接脚本需要匹配的 LLVM 工具和获准输入，重跑之前应先核对各实验的 G0。Phase 3.1 中的静态页覆盖和加权距离有公开对照，真机数据条件见[项目状态](STATUS.md)。
