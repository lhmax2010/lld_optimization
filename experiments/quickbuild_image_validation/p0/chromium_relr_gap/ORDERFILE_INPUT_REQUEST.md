# Orderfile Session handoff: existing Chromium link evidence

The shared `Orderfile/` tree currently contains Chromium source revision `ddd1009452ea79f932dc850582fdaa3e9980effb` GN/spec snippets and a published build-log index. Its saved `ld.argv.json`/real-link input sets are for FFmpeg `libavcodec`; no Chromium final Ninja `SOLINK` argv or response file was found in that tree. No other workspace or whole-disk search was performed.

If the Orderfile Session already retained same-revision Chromium inputs, provide **paths and SHA-256 only** for:

1. `libchromium-impl.so` and `libv8.so` target `ninja -t commands` output or equivalent final Clang/LLD process argv, including order and every `@response` file with expansion.
2. Generated `build.ninja`/toolchain rule and `args.gn` proving the target-specific `use_lld`, `-shared`, `-fuse-ld`, `--pack-dyn-relocs`/`-z pack`/`-z nopack`, `-T`/script, partition and other special flags.
3. Actual `clang` and `ld.lld` executable path, version, SHA-256 and package VCS used by that link, plus retained libc.so.6 path/hash/version definitions and `ld-linux.so.3` dependency.
4. Input object/archive membership and dependency identity sufficient to show that the evidence corresponds to `chromium-efl` `1.1.144-1`, source `ddd1009...`, headed ARMv7l profile `20261127.023012` or to state the precise mismatch.

Existing inputs only. **Do not rebuild Chromium, run a new QuickBuild, or modify the Orderfile experiment for this request.** If such artifacts were never captured, reply `NOT_CAPTURED`; the Guard exclusion cause remains UNKNOWN until a separately authorized future package build records the link.
