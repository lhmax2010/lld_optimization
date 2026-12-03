# Generation v0.3 · M6 联合准备

入口读取固定 AutoFDO 仓库的 M6 解析器，重新验证输入与训练／Release ELF 身份，为 J3–J7 生成和验证三库名单。现阶段只有离线合成夹具验证，真实输入未共享。 [当前状态](JOINT_GENERATION_STATUS.md) · [资产审查](M6_ASSET_REVIEW.md) · [J0–J8 准入](JOINT_POC_GENERATION_PLAN.md)

## 离线准备验证

`AUTOFDO_REPO` 指向含有固定 M6 commit 的本地 Git 仓库，`LLVM_PROFDATA` 指向 LLVM 22.1.8。若使用 ARM 工具，再设置 `JOINT_TEST_SYSROOT` 并确保环境已有 `qemu-arm-static`。集成测试只使用明确标记 `SYNTHETIC_TEST_FIXTURE` 的手工 ELF/Map、Entry 和 Profile 夹具，Profile 工具只执行 merge/show/order。

~~~bash
scope=Orderfile/workflow/joint_generation
JOINT_TEST_M6_REPO="$AUTOFDO_REPO" JOINT_TEST_LLVM_PROFDATA="$LLVM_PROFDATA" +  python3 -B "$scope/test_joint.py" -v
python3 -B Orderfile/workflow/llvm/check.py
python3 -B Orderfile/workflow/strategy/check.py
~~~

## 正式输入到位后的生成命令

在受控、已提交的 Orderfile 工作区运行。每臂单独提供 manifest，将 `JOINT_MANIFEST` 指向相应的受控文件，并选择尚未创建的 Orderfile 子目录。输入字段见共享契约。LLVM BP 和 Temporal 需要 `profdata.tool={path,sha256}`；ARM runner 可另提供 `profdata.launcher={tool:{path,sha256},cpu:cortex-a15,sysroot}`。

~~~bash
python3 -B Orderfile/workflow/joint_generation/run.py +  --manifest "$JOINT_MANIFEST" --autofdo-repo "$AUTOFDO_REPO" --out "$JOINT_OUTPUT"
~~~

`generation.json` 给出每 DSO 的算法、订单 SHA256、重复哈希、生成器 commit 和 LLD 配置待确认状态。`Build_Manifest.json`、`traces.jsonl`、`Identity_Mapping.tsv`、`Unmatched_And_Ambiguous.tsv` 随本地受控输出保存。未通过身份门禁时输出诊断，无 LLD 名单。真实输出应按共享资产的公开许可单独审查。 [Trace/Manifest](SHARED_TRACE_SCHEMA.md) · [身份与内联](SHARED_IDENTITY_SCHEMA.md)
