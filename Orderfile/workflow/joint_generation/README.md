# Generation v0.3 · M6 联合准备

入口读取固定 AutoFDO 仓库的 M6 解析器，重新验证输入与训练／Release ELF 身份，为 J3–J7 生成和验证三库名单。已验证产出门禁与真实训练输入。A-DEF 参考 Map 和部署等价回执未交付，实际生成 0/15 份。 [当前状态](JOINT_GENERATION_STATUS.md) · [资产审查](M6_ASSET_REVIEW.md) · [J0–J8 准入](JOINT_POC_GENERATION_PLAN.md)

## 离线准备验证

`AUTOFDO_REPO` 指向含有固定 M6 commit 的本地 Git 仓库，`LLVM_PROFDATA` 指向 LLVM 22.1.8。若使用 ARM 工具，再设置 `JOINT_TEST_SYSROOT` 并确保环境已有 `qemu-arm-static`。集成测试只使用明确标记 `SYNTHETIC_TEST_FIXTURE` 的手工 ELF/Map、Entry 和 Profile 夹具，Profile 工具只执行 merge/show/order。

~~~bash
scope=Orderfile/workflow/joint_generation
JOINT_TEST_M6_REPO="$AUTOFDO_REPO" JOINT_TEST_LLVM_PROFDATA="$LLVM_PROFDATA" \
  python3 -B "$scope/test_joint.py" -v
python3 -B "$scope/test_admission.py" -v
python3 -B Orderfile/workflow/llvm/check.py
python3 -B Orderfile/workflow/strategy/check.py
~~~

## 真实 M6 资产离线核验

`AUTOFDO_REPO` 指向保有固定准备与共享提交、本地历史 ELF、封存链接输入和固定 LLVM 工具的 M6 工作区。将 `JOINT_AUDIT_OUTPUT` 指向本地受控且尚未创建的 Orderfile 子目录。核验原 TSV、共享 JSONL、封存闭包及真实 profraw，逐库生成诊断。

~~~bash
python3 -B Orderfile/workflow/joint_generation/admission/audit.py \
  --autofdo-repo "$AUTOFDO_REPO" --out "$JOINT_AUDIT_OUTPUT"
~~~

审计成功表示固定证据可读且一致。当前出具 BLOCKED 门禁，审计入口不生成 LLD 名单。将 `PRIVATE_IDENTITY_MAPPING.tsv` 留在访问受限目录。 [公开准入回执](admission/JOINT_ASSET_ADMISSION_REPORT.md) · [Joint G0](admission/JOINT_G0_DRAFT.md)

复核整改中新增的真实训练 DWARF、Profile TU 和内联候选时，在现有环境提供 `pyelftools==0.32`，选择另一个受控输出目录。

~~~bash
python3 -B Orderfile/workflow/joint_generation/admission/remediation.py \
  --autofdo-repo "$AUTOFDO_REPO" --out "$JOINT_REMEDIATION_OUTPUT"
~~~

## 正式输入到位后的生成命令

在受控、已提交的 Orderfile 工作区运行。每臂单独提供 manifest，将 `JOINT_MANIFEST` 指向相应的受控文件，并选择尚未创建的 Orderfile 子目录。输入字段见共享契约。REAL 从固定 M6 Git 对象读取 TSV/profraw。LLVM BP 和 Temporal 需要 `profdata.tool={path,sha256}`；ARM runner 可另提供 `profdata.launcher={tool:{path,sha256},cpu:cortex-a15,sysroot}`。

~~~bash
python3 -B Orderfile/workflow/joint_generation/run.py \
  --manifest "$JOINT_MANIFEST" --autofdo-repo "$AUTOFDO_REPO" --out "$JOINT_OUTPUT"
~~~

`generation.json` 给出每库 native/release 名单的两次 SHA256、生成器 commit、训练输入与投影规则哈希。只有 `release.order` 供 LLD。J5/J6 的合成载体标记 `TRACE_ONLY_SYNTHETIC`，仅在临时目录供 llvm-profdata merge/show/order 使用。J7 直接消费固定真实 profraw。`Build_Manifest.json`、`traces.jsonl`、`Identity_Mapping.tsv`、`Unmatched_And_Ambiguous.tsv` 随本地受控输出保存。未通过身份门禁时输出诊断，无 LLD 名单。真实输出应按共享资产的公开许可单独审查。 [Trace/Manifest](SHARED_TRACE_SCHEMA.md) · [身份与内联](SHARED_IDENTITY_SCHEMA.md)

## AutoFDO 交接契约

- 每库 `release.providers[dso]` 提供 A-DEF reference ELF、同 Build ID debug ELF、reference Map、ET_REL 与 TU。ET_REL 必须匹配固定 shared seal。三库规范摘要写入 `release.joint_closure_sha256`。参考 ELF 与部署 ELF 各自保留 Build ID。
- `deployment_equivalence` 引用已哈希的 `joint-deployment-equivalence-v1`。字段见校验器，引用原 seal、LLD、reproduction SHA、reference ELF 与 Map SHA、两个 Build ID、部署 ELF，以及原始 reference link receipt。链接回执应绑定原 response，只允许调整输出 ELF 与 Map 路径。实际等价校验运行于已收到资产的只读输入。
- `Training_Generator_Input.json` 将每库按轮、带权、已核验的完整训练身份交给 J1/J2 的 Median Rank。用相同的后投影 API `release_projection` 处理排序后的名单，并按 J3–J7 记录输入和投影策略 SHA。J8 的原生输入与去除规则由 AutoFDO 按联合预登记确认，始终绑定同一闭包。待各方回执齐备，使用以下命令检查配对。

~~~bash
python3 -B Orderfile/workflow/joint_generation/joint_check.py \
  "$J1_RECEIPT" "$J2_RECEIPT" "$J3_RECEIPT" "$J4_RECEIPT" "$J5_RECEIPT" "$J6_RECEIPT" "$J7_RECEIPT" "$J8_RECEIPT"
~~~

[部署准入和剩余工作](admission/REAL_ASSET_ADMISSION_REPORT.md) · [身份门禁](admission/IDENTITY_ADMISSION_REPORT.md)
