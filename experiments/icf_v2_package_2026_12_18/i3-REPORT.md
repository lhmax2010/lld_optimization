# I‑3 · Tizen Safe ICF v2 沙盒验证

### 起点与提交范围

仅 fetch 了 `platform/upstream/llvm` 的 `sandbox/liushanshan/lld-qb-icf`。起点为 `96bcbbe63379f1cb45e1c08f3ff7aa98abcb6a90`，符合任务书。使用仓库原有身份在分离的工作树中按 03a → 04 → 04a → 05 → 05a → 05b 逐个 `git apply --index` 并提交。最终路径清单和 `git diff --check` 通过，改动只涉及 `lld/ELF/ICF.cpp` 和补丁所列的 `lld/test/ELF` 文件。[六个提交](i3-commits.json) · [差异统计](i3-diff-stat.txt)

### 构建口径

独立源码和构建目录放在空间充足的实验 scratch。复用 I‑2 的宿主 Clang、Release、静态 x86-64、ThinLTO 和目标架构配置。Git 工作树会给 `getLLDVersion()` 提供 VCS 元数据，而 I‑2 的 SRPM 归档中没有该后缀。初次编译因此提前停止，在同一构建目录以 `LLVM_APPEND_VC_REV=OFF` 恢复，以匹配 I‑2 写入 ELF `.comment` 的发布版标识。该调整只涉及本地 CMake 配置。[构建脚本](i3-build.sh)

### 验证结果

精确提交 `ad5c49d75026de0e8d8276be05f6ce58b4f70700` 的静态 LLD 22.1.8 构建成功，SHA-256 `636cbe4b48f4200acc54cc3a0357c8f1e0feaa66dcd741755bc331cc80b94cfc`。完整 `check-lld` 发现 3,184 项，2,559 通过、0 失败、625 不支持，满足 I‑2b 门槛。使用这枚链接器重放 I‑1b 的全部 14 条 Dali 最终链接，14/14 输出与 I‑1b L2 逐字节一致。[构建及回归](i3-build-summary.json) · [逐 ELF 结果](i3-replay.csv)

### Gerrit 推送 · BLOCKED

推送前 `git ls-remote` 再次确认远端头为 `96bcbbe63379f1cb45e1c08f3ff7aa98abcb6a90`。唯一一次普通快进推送退出 128，SSH 公钥认证失败。按任务书停止 Gerrit 操作，推送后远端头为 `NOT_VERIFIED`。六个提交保留在本地工作树。[推送结果及原始日志 SHA-256](i3-push-result.json)

```text
liushanshan@review.tizen.org: Permission denied (publickey).
fatal: Could not read from remote repository.

Please make sure you have the correct access rights
and the repository exists.
```
