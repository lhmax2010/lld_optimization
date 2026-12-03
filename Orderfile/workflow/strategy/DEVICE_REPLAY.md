# RPi4 Software-only 复现

设备须为获准的 Raspberry Pi 4、ARMv7l Tizen，普通调试用户。保持系统库、配置、服务和 Kernel 原样。复用 Phase 3 的 `decode_release.c` 和 PMU 探针，小型计时夹具复用同一解码循环。 [L3 计划](../../research/phase3/PHASE3_L3_EXECUTION_PLAN.md)

以下路径变量指向已有冻结输入与本轮主机输出。 `DEVICE` 由设备负责人提供。输出目录使用新的 `Orderfile/` 子目录。

~~~bash
dir=Orderfile/workflow/strategy
python3 -B "$dir/prepare_device.py" --strategy "$STRATEGY_RUN" \
  --sdk "$TEMPORAL_SDK" --v01 "$WORKFLOW_V01" --retained "$RELEASE_EVIDENCE" \
  --harness "$DECODE_RELEASE" --held-out "$HELD_OUT_COLLECTION" --pmu "$RETAINED_PMU_PROBE" \
  --out Orderfile/strategy-board-payload
python3 -Bu "$dir/device.py" --serial "$DEVICE" --prepared Orderfile/strategy-board-payload \
  --out Orderfile/strategy-board-run
python3 -B "$dir/device_stats.py" --raw Orderfile/strategy-board-run/REAL_DEVICE_RAW_RESULTS.tsv \
  --out Orderfile/strategy-board-run/REAL_DEVICE_COMPARISON.tsv
~~~

计时窗口从独立启动器 fork 后、exec 前的 monotonic 时间到实际首帧／末帧。子进程的 CPU、页错误和上下文切换从冷暖文件准备中分离。各组同样锁在 CPU 3，单线程解码。启动使用受控 `LD_LIBRARY_PATH` 和 Tizen loader 的显式 `--library-path`，实际装载在每轮用路径与映射 Build ID 对照。I420 输出校验独立运行，计时样本不写 YUV。内存观测是独立首帧／末帧运行，通过 `/proc/self/smaps` 记录目标 DSO r-x 和整个单进程的 RSS/PSS。

对隔离 DSO 和当前输入执行文件级 `posix_fadvise` 或预读，并在 exec 前读取两者的 mincore 页状态。冷态需要两者均为零页，暖态需要两者均全驻留。其余为 `PROCESS_START_ONLY`。共享库和 OS 的缓存不做全局驱逐。原始行保留请求状态、实际状态和计数。

六组在每个场景、缓存和采样条件先洗牌一次，再按块循环移位，每六块反转一次。统计排除失败行，只配对同一场景、阶段、缓存状态和块。IQR 采用 inclusive quartiles，至少 8 对且分母为正时用固定种子做 20,000 次配对 bootstrap。计时分析同时列出忽略平局的双侧精确符号检验。内存 n=3，仅作描述。区间和 p 值未做多重比较校正。真实 PMU 数值依据探针。

公开 RAW 保留历史字段 `loaded_sha256`，其值为部署 manifest 期望 SHA256。各次运行直接核验实际装载路径和 Build ID。设备唯一标识留在受控原件，公开证据经脚本脱敏和组装。 [组装与离线复算](EVIDENCE_PROVENANCE.md)
