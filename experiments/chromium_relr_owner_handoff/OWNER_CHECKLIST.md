# Chromium owner：正常构建周期 RELR 单包 A/B 交接清单

本单不请求立即构建。目标先限定 `libchromium-impl.so`；`libv8.so` 另开独立实验。组件显式 opt-in 与 Guard 默认策略分别验收。

## 构建前：身份与 Guard 排除原因

- [ ] 固定 `chromium-efl` 源码修订、spec/补丁、GN args、依赖 RPM 与输入对象/归档内容哈希；记录目标镜像、loader、libc、CPU/ABI。
- [ ] 在正常 Baseline 构建中记录**实际进程**的 Clang/LLD 路径、版本、VCS、SHA-256；保存最终 linker argv、所有 `@rsp` 的原始字节/哈希与展开顺序、Ninja 规则、完整日志。
- [ ] 保存链接时 `libc.so.6` 输入路径/哈希、`ld-linux.so.3` DT_NEEDED、`GLIBC_ABI_DT_RELR` 版本定义及 `--as-needed` 保留情况；逐项标注 Guard 谓词，无法证明填 `UNKNOWN`。
- [ ] 确认 Baseline 未启用 RELR，且目标使用预期的 LLD。若 loader/libc 不兼容、特殊链接保护或明确 opt-out 生效，停止显式 RELR Candidate 并说明原因。

## 单变量构建与证据

- [ ] Baseline 保持原有配置；Candidate 只为主库最终链接新增 `-Wl,-z,pack-relative-relocs`，保存完整 diff。编译、其他链接选项、依赖、strip 和 RPM 打包相同。
- [ ] 两侧保存完整构建日志、最终 linker argv/rsp、实际 LLD 哈希、Link Map、libc 输入身份、输入成员清单、ELF/RPM SHA-256。Map 若需额外诊断选项，两侧使用完全相同选项并验证不改变加载内容。
- [ ] 从实际链接进程确认选项到达 LLD 且未被覆盖；Candidate 有有效 `.relr.dyn`、DT_RELR/DT_RELRSZ/DT_RELRENT 和预期 `GLIBC_ABI_DT_RELR` 需求。

## 结果门禁

- [ ] 解码 RELR，核对相对重定位目标数量、节内归属、隐式 addend、越界/重复/遗漏；不以原始地址相同作为唯一标准。
- [ ] 比较 ELF/RPM、各重定位表、PT_LOAD/RELRO、SONAME/DT_NEEDED、导出符号/版本及 GNU_STACK、BIND_NOW、TEXTREL、W^X。
- [ ] 同设备/loader/libc 先过加载 smoke，再运行 WRT/webview 页面、JS/V8、网络、媒体、插件、异常及稳定性场景；记录目标文件映射内存、加载 CPU/时延/缺页和原始日志。
- [ ] 明确区分 `STATIC_RELOCATION`、`ABI_SECURITY`、`FUNCTIONAL`、`RUNTIME_MEMORY`、`RUNTIME_PERFORMANCE` 状态。未测试即 `NOT_TESTED`；遇身份不一致、loader/业务/安全错误立即停止。
- [ ] 交回 Guard 排除原因与证据；若显式实验通过，**仍单独**评估默认 Guard 策略，不用组件结果证明全局覆盖。

现有证据入口：[覆盖缺口专项](../quickbuild_image_validation/p0/chromium_relr_gap/REPORT.md)、[匹配镜像配对数据](../quickbuild_image_validation/matched_baseline_1247737/relr-elf-pairs.csv)、[G0 实测](../system_runtime_memory_hotspots/g0/run_20261203_root/REPORT.md)、[Guard 补丁摘录](../quickbuild_image_validation/p0/chromium_relr_gap/EVIDENCE_EXCERPTS.md)。
