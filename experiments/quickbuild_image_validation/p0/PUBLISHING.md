# Published evidence subset

This directory contains the P0 reports, comparison tables, parsers, source and RPM metadata, ELF scan summaries, focused build logs and hashes. It mirrors the workspace experiment at `experiments/quickbuild_image_validation/p0/`.

Large published image archives, RPM/source RPM payloads, debug files, extracted ELF samples and the remaining package logs are omitted from Git. Their official URLs and SHA-256 values are recorded in `download-verification.json`, `metadata-evidence.json`, `logs-manifest.json`, `source-payload-evidence.json` and `artifact-sha256.json`. The latter is a **manifest of the complete local experiment**, so some listed paths are intentionally absent from this Git repository. The previous Phase 4A RELR result is included only as the small subset needed for the new comparison; its original report and evidence remain in the workspace.

Raw `.ks` image recipes are also omitted because they contain a default account password. `inputs-comparison.json` records the reproducible normalized comparison, while `scripts/check_inputs.py` can recompute it after the public `.ks` files are fetched by `scripts/fetch_metadata.py`. The downloaded raw files must be handled under the same credential-review rule before publication.

The focused logs in this Git subset cover LWE, linux-rpi, nsjail and libphonenumber where relevant. The complete 1,005-log sets for each build are available by the published URLs in `logs-manifest.json`; no log content or toolchain binary was executed in this validation. The scripts that rescan images require downloading the archived image payloads and prior Phase 4A inputs listed in `COMMANDS.md`.

This subset does not change the central conclusion: the two candidates have demonstrable ELF-level effects, but neither has a strict single-variable whole-image baseline. Nothing in this repository documents a device flash or a real-device image-level PSS result.
