# Standalone 实际执行记录

**PASS。** 在 Ubuntu 24.04.5 x86_64 的空运行目录中，使用官方 LLVM 22.1.8 和已验签的 FFmpeg 8.0.1，执行 `workflow.sh run --work-dir "$OF_WORK" --llvm-dir "$LLVM_ROOT" --jobs 12`。已下载的上游源码 tarball 通过 `--source-tar` 传入，源码、对象、素材、Profile 和名单均在该运行中生成。命令退出 0。 [源码、工具和输入哈希](evidence/RUN_RECEIPT.json)

两次单线程训练分别生成了独立的 codec profraw，合并保留两条各 212 项的首次执行序列。LLVM BP 和 Google Clustering 均输出 212 项训练身份，精确绑定 205 项（96.70%）。4 项缺失 Release 独立定义，3 项缺失 Training 独立定义。已验证两种候选的 LLD 实际放置顺序，默认 BP 的名单及最终验证摘要在同一闭包上重复生成字节一致。 [LLVM BP 名单](evidence/llvm-bp/libavcodec.order) · [Google 名单](evidence/google/libavcodec.order)

| 产物 | LLD 名单项 | 4 KiB 覆盖页 | 64 KiB 覆盖页 | .text 字节 | ELF 字节 | I420 验证 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Baseline | 0 | 49 | 8 | 463,791 | 2,934,216 | 72 帧参考输出 |
| LLVM BP | 205 | 26 | 2 | 463,839 | 2,934,264 | 72 帧字节一致 |
| Google Clustering | 205 | 26 | 2 | 463,839 | 2,934,264 | 72 帧字节一致 |

原 Release ELF 与 baseline linker replay 字节一致。两种候选使用同一封存输入，加载日志确认了实际使用的 codec 路径，两种候选的动态符号及依赖签名与基线一致。72 帧包含两个训练视频的 42 帧及独立留出视频的 30 帧。页数按相同 205 个被排名函数的 ELF 虚拟地址范围计算，候选均为 4 KiB 页减少 46.94%，64 KiB 页减少 75%。`.eh_frame` 和 `.eh_frame_hdr` 大小一致。运行性能未测量。 [量化 TSV](evidence/COMPARISON.tsv) · [操作指南](USER_GUIDE.md)
