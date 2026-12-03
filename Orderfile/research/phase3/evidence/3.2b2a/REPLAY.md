# Phase 3.2b-2a 复验

需要 Phase 3.1 的原始锁定 build、已留存 R-A1 三次实物、原 LLD 与 SDK 路径，以及 Phase 3.2b-1R 原 indexed profile。公开版本将原始受控路径替换成 @RELEASE_BUILD@、@RELEASE_STAGE@、@RELEASE_SYSROOT@、@PINNED_LLVM@、@RELEASE_EVIDENCE@ 和 @RUN@。ELF 和完整 Map 原件及原始日志用 SHA256 核对。 [G0](g0.json) · [重复性与原始摘要](repeatability.json)

```bash
set -euo pipefail
export TEMPORAL_SDK=/path/to/retained-phase3.2a-sdk
export RELEASE_EVIDENCE=/path/to/retained-Orderfile/research/phase3/evidence
export E0_RUN=$(mktemp -d)
python3 -B run_e0.py --evidence "$RELEASE_EVIDENCE" --output "$E0_RUN"
python3 -B audit_e0.py --evidence "$RELEASE_EVIDENCE" --work "$E0_RUN"
```

脚本校验 R-A1 的原始工作目录和归档哈希，在空闲的原 link staging 路径输出 R-E0，并把每次产物移动到新的隔离目录。Release 输入仅用于读取。审计调用原 Validator 和 Phase 3.1 的只读证据脚本。Map 中 demangled 名的额外解析使用 ET_REL 精确符号及可复核的节内偏移。 [实际节序](ranked-placement.tsv) · [保留的 87 条边](fixed-87-edges.tsv)

现有 ARM FFmpeg CLI 的 QEMU 功能复验使用原两份公开 FATE 输入。需要 QEMU user-mode、strace 和包含原样本的隔离目录。仅验证正确 DSO、可解码、帧数、尺寸和格式。

```bash
export TRAINING_COLLECTION=/path/to/retained-Phase-3.2b1/collection
bash smoke.sh
```
