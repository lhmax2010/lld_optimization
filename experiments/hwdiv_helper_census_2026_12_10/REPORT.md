# T6: ARM division helper image census

**Status: BLOCKED (input prerequisite).** No census or performance measurement was run.

The task requires the previously extracted 2,838 rootfs ELF files from the Baseline 1247737 image. A bounded check of the known Baseline artifact directory found only the downloaded compressed image and the previously generated inventory/detail metadata. There is no extracted rootfs directory or rootfs image at the documented paths. The existing inventory was produced by an in-memory image reader; it does not supply the executable segment bytes needed for exact matching against `libgcc.a` helpers. The available GCC 14.2.0 archive has SHA-256 `da79f0c5f62aee109eb85fbef8a3881fa38a33bd035d63dc176d223bee8c9fda`.

Evidence: [input check](input-check.json). The check inspected only the known local Baseline paths and did not download, extract, mount, or scan the whole image.

Consequently the number of ELF files with static 32-bit or 64-bit helper copies, their aggregate bytes, and dynamic helper import coverage are **NOT_TESTED**. No image-wide code-size bound, PSS, performance, or ISA conclusion can be inferred from this task.

To resume, provide the already extracted Baseline 1247737 rootfs ELF tree, or explicitly authorize an isolated extraction of the existing local archive. Preserve the image identity and use the recorded GCC archive for exact executable-segment matching. The 2-hour task limit should begin when that input is available.
