# Intranet-only TV product identity projection

Run this **on the authorized internal machine** after the TV owner supplies the actual product archive path and official/owner SHA-256. The script only reads the given image file, package manifest, optional already-extracted **read-only** rootfs selected ELF, and optional kernel image/config. It does not download, mount, extract, recursively scan, modify or upload any product artifact.

```sh
python3 collect_identity.py \
  --product-id '<exact TV SKU/build ID>' \
  --image '<approved local image archive>' \
  --expected-image-sha256 '<official or owner SHA-256>' \
  --packages '<approved installed-package manifest>' \
  --rootfs '<already extracted read-only rootfs, if available>' \
  --elf-path /usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so \
  --kernel-image '<actual kernel boot image, if available>' \
  --kernel-config '<actual frozen .config, if available>' \
  --kernel-source-commit '<actual kernel Git SHA, if known>' \
  --output-dir '<approved private evidence directory>'
```

Omit optional arguments if unavailable; such fields remain null. The selected package entries contain only names and hashes of original manifest lines, not version/VCS text. The output still contains product ID and selected file identities: **the TV owner must inspect and authorize this summary before sharing**. Keep the full image, package manifest, kernel source/config and extracted rootfs on the internal machine. Use the resulting JSON as the `product_manifest` in a build task's private `manifest.local.json`, with its SHA-256.

The script cannot prove runtime usage from installation alone. A TV owner must separately supply a workload/process mapping or profile and approve the selected component list. Current workstation results remain headed RPi4 evidence until this projection is returned and checked.
