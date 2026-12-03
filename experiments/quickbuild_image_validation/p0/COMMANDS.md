# Reproduction and evidence commands

All scripts write only below this directory. They reuse existing Phase 4A readers and the previously downloaded RELR archive. Run from the repository root; first verify free space before downloading.

```sh
df -h experiments/quickbuild_image_validation/p0
python3 experiments/quickbuild_image_validation/p0/scripts/download_images.py
python3 experiments/quickbuild_image_validation/p0/scripts/fetch_metadata.py
python3 experiments/quickbuild_image_validation/p0/scripts/fetch_logs.py
python3 experiments/quickbuild_image_validation/p0/scripts/run_inventory.py
python3 experiments/quickbuild_image_validation/p0/scripts/scan_boot.py
python3 experiments/quickbuild_image_validation/p0/scripts/audit_logs.py
python3 experiments/quickbuild_image_validation/p0/scripts/analyze.py
python3 experiments/quickbuild_image_validation/p0/scripts/icf_symbol_evidence.py
python3 experiments/quickbuild_image_validation/p0/scripts/finish_tables.py
python3 experiments/quickbuild_image_validation/p0/scripts/rpm_tables.py
python3 experiments/quickbuild_image_validation/p0/scripts/coverage_tables.py
python3 experiments/quickbuild_image_validation/p0/scripts/check_inputs.py
```

The last two generators are rerunnable; `finish_tables.py` refreshes `artifact-sha256.json`. `icf_symbol_evidence.py` uses the already downloaded LWE debuginfo RPMs in `debug/`. Official image SHA256SUMS, RPM metadata, source manifests, image config and build logs are in `raw/` and `logs/`; their provenance URLs/hashes are in `metadata-evidence.json`, `download-verification.json` and `logs-manifest.json`. The RELR candidate archive and all prior Phase 4A outputs remain in `experiments/guarded_relr_image_validation/1245047/`.

The image reader treats the ext4 image and gzip/newc initramfs as bytes without mounting. `scan_boot.py` counts ramdisk ELF payload copies separately from runtime rootfs entries. `comparison-summary.json`, paired CSVs and `all-image-summary.json` hold machine-readable measurements. The published build logs do not contain a trustworthy per-link `execve` binary hash; `toolchain/arm-lld-hashes.json` identifies ARM binaries packaged in the two new snapshots and must not be described as the build-host linker process hash.
