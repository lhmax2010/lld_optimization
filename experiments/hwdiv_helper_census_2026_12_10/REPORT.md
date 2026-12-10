# T6: ARM division helper image census

**Status: BLOCKED (input prerequisite).** No census or performance measurement was run.

The task requires the previously extracted 2,838 rootfs ELF files from the Baseline 1247737 image. A bounded check of the known Baseline artifact directory found only the downloaded compressed image and the previously generated inventory/detail metadata. There is no extracted rootfs directory or rootfs image at the documented paths. The existing inventory was produced by an in-memory image reader; it does not supply the executable segment bytes needed for exact matching against `libgcc.a` helpers. The available GCC 14.2.0 archive has SHA-256 `da79f0c5f62aee109eb85fbef8a3881fa38a33bd035d63dc176d223bee8c9fda`.

Evidence: [input check](input-check.json). The check inspected only the known local Baseline paths and did not download, extract, mount, or scan the whole image.

Consequently the number of ELF files with static 32-bit or 64-bit helper copies, their aggregate bytes, and dynamic helper import coverage are **NOT_TESTED**. No image-wide code-size bound, PSS, performance, or ISA conclusion can be inferred from this task.

To resume, provide the already extracted Baseline 1247737 rootfs ELF tree, or explicitly authorize an isolated extraction of the existing local archive. Preserve the image identity and use the recorded GCC archive for exact executable-segment matching. The 2-hour task limit should begin when that input is available.

## R2 D4 completion (2026-12-10)

**Status: PASS for the bounded rootfs census.** The preceding BLOCKED record describes the earlier T6 attempt. The R2 task explicitly authorized user-space extraction of the already downloaded Baseline archive. Its SHA-256 was `3a47ea9c7ea05c3f9756ecd265694996a04cc52e23e269c1f0ff93f46c536207`. NVMe free space was 41.2 GiB before extraction and 38.8 GiB afterward, exceeding the 30/20 GiB gates. Only `rootfs.img` was extracted from the archive with `tar`; `debugfs -R rdump` extracted it to local NVMe scratch. No mount, sudo, download, or system change was used. The raw rootfs remains local.

The existing inventory contains 2,838 ELF across image partitions: **2,837 in rootfs.img** and one in system-data.img. The extracted rootfs has 3,000 ELF paths when hardlink aliases are included. The path sets matched exactly, and all 2,837 primary rootfs ELF SHA-256 hashes matched the inventory. The one system-data ELF is outside this rootfs census. The GCC 14.2 archive SHA-256 matched `da79f0c5f62aee109eb85fbef8a3881fa38a33bd035d63dc176d223bee8c9fda`.

| Helper class | Rootfs ELF with static match | Nonoverlapping matched `.text` bytes | ELF with dynamic import |
|---|---:|---:|---:|
| 32-bit division | 448 | 409,816 | 317 |
| 64-bit division | 357 | 129,432 | 233 |
| Integer/float conversion | 210 | 196,152 | 165 |
| Any class (deduplicated) | 594 | 735,400 | 425 |

The 32-bit hardware-division opportunity is **at most 409,816 matched code bytes** in this rootfs. Converting all identified helper copies to shared bindings has a **735,400-byte matched-code upper bound**. These are separate static ceilings; the latter contains the former and they must not be added. Neither bound predicts final ELF/RPM size, device ISA applicability, PSS, or performance. The 64-bit helpers are not made redundant by ARM's 32-bit hardware divide instructions. The report counts unique inventory primary ELF once; hardlink paths are not multiplied.

The [census script](../r2_2026_12_10/census_libgcc_image.py) searched executable PT_LOAD bytes. Members with no relocation required exact member `.text` bytes. For relocated members, only four-byte relocation fields were masked; all other bytes, including two independent anchors of at least eight bytes, had to match in the same aligned span. Every pattern retained at least 24 unmasked bytes. Mutating two unmasked bytes in every pattern produced **zero** matches across the scanned image (negative control). This reduces accidental matches but cannot prove each match's source archive or that a link change would remove all matched bytes. Dynamic imports were counted separately from `.dynsym` undefined names.

[Summary CSV](helper-census-summary.csv) and [method manifest](helper-census-method.json) are public, sanitized evidence. The local per-ELF raw CSV SHA-256 is `2ace7d217c68e33904107560a330421b398486ecc1de8e914fb3c2fbbd90358a`; the local JSON summary SHA-256 is `4388618b808424c411d82f47f44020de9631577c8882759eeaa46c1562b6b05d`. Detailed ELF paths and extracted product files remain local.

Remaining checks before a hardware-divide or shared-helper product change: verify the precise target CPU/ISA and floating-point ABI, perform controlled same-input relinks, compare ABI and runtime dependency versions, and measure actual device performance/memory. Those checks are **NOT_TESTED** here.
