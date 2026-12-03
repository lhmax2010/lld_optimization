# Focused read-only evidence excerpts

Original full-file hashes are in `EVIDENCE_SHA256.txt`; large logs and ELF samples remain local. Line numbers below refer to the original uncompressed files.

## Candidate Chromium build

`experiments/guarded_relr_image_validation/1245047/logs/candidate/chromium-efl.buildlog.txt.gz`

```text
388: [   18s] [97/623] keeping clang-accel-x86_64-armv7l-0.4-2.3
650: [   20s] [359/623] keeping llvm-22.1.8-3.1
657: [   20s] [366/623] keeping clang-22.1.8-3.1
1511: [  562s] Executing(%build): /bin/sh -e /var/tmp/rpm-tmp.64JI2r
1609: [  565s] + export CC=armv7l-tizen-linux-gnueabi-clang CXX=armv7l-tizen-linux-gnueabi-clang++
1654: [  566s] + ./tizen_src/build/gn_chromiumefl.sh is_tizen=true 'lib_ro_root_dir="/usr/share/chromium-efl"' 'app_ro_root_dir="/usr/apps/org.tizen.chromium-efl"' 'app_rw_root_dir="/opt/usr/globalapps/org.tizen.chromium-efl"' 'app_upgrade_shared_dir="/opt/usr/globalapps/org.tizen.chromium-efl-upgrade/shared"' 'package_id="org.tizen.chromium-efl"' tizen_version=110 tizen_version_major=11 tizen_version_minor=0 tizen_version_patch=0 exclude_unwind_tables=false enable_mlgo=false tizen_passkey_support=true use_wayland=true is_clang=true use_system_icu=true use_system_vpx=true tizen_release_build=false build_chrome=true tizen_video_assistant=true enable_rust=true build_wv=true use_ecore=true use_tcore_by_default=false enable_ewk_interface=true ozone_auto_platforms=false enable_wrt_js=true enable_process_group=false tizen_atmos_decoder_enable=false 'xwalk_extension_path="/usr/lib/tizen-extensions-crosswalk"' 'xwalk_extension_service_path="/usr/lib/tizen-extensions-crosswalk-service"' enable_platform_api_wrapper=false disable_node_v8_component=false
1737: [  567s]     * use_lld=true
1804: [  579s] + ninja -j20 -C out.chrome.tz_v11.0.standard.armv7l wrt wrt-service wrt-service-launcher node-runtime ewk-interface chrome_tizen chrome_tizen mini_browser efl_webprocess chromium-ewk webview_samples
24180: [ 2315s] [19497/51354] SOLINK ./libv8.so
63831: [ 8099s] [51329/51354] SOLINK ./libchromium-impl.so
64325: [ 8102s] + install -m 0644 out.chrome.tz_v11.0.standard.armv7l/libchromium-impl.so /home/abuild/rpmbuild/BUILDROOT/chromium-efl-1.1.144-1.arm/usr/share/chromium-efl/lib/
64326: [ 8102s] + install -m 0644 out.chrome.tz_v11.0.standard.armv7l/libv8.so /home/abuild/rpmbuild/BUILDROOT/chromium-efl-1.1.144-1.arm/usr/share/chromium-efl/lib/
64448: [ 8102s] -rw-r--r-- 1 abuild abuild 1085545564 Dec  1 13:36 /home/abuild/rpmbuild/BUILDROOT/chromium-efl-1.1.144-1.arm/usr/share/chromium-efl/lib/libchromium-impl.so
```

## Reference Chromium build

`experiments/guarded_relr_image_validation/1245047/logs/reference/chromium-efl.buildlog.txt.gz`

```text
1714: [  595s] + ninja -j20 -C out.chrome.tz_v11.0.standard.armv7l wrt wrt-service wrt-service-launcher node-runtime ewk-interface chrome_tizen chrome_tizen mini_browser efl_webprocess chromium-ewk webview_samples
24078: [ 2325s] [19485/51354] SOLINK ./libv8.so
63741: [ 8082s] [51329/51354] SOLINK ./libchromium-impl.so
64235: [ 8085s] + install -m 0644 out.chrome.tz_v11.0.standard.armv7l/libchromium-impl.so /home/abuild/rpmbuild/BUILDROOT/chromium-efl-1.1.144-1.arm/usr/share/chromium-efl/lib/
64236: [ 8085s] + install -m 0644 out.chrome.tz_v11.0.standard.armv7l/libv8.so /home/abuild/rpmbuild/BUILDROOT/chromium-efl-1.1.144-1.arm/usr/share/chromium-efl/lib/
64358: [ 8085s] -rw-r--r-- 1 abuild abuild 1085545564 Nov 27 07:03 /home/abuild/rpmbuild/BUILDROOT/chromium-efl-1.1.144-1.arm/usr/share/chromium-efl/lib/libchromium-impl.so
```

## GN linker intent and conditional explicit RELR

`Orderfile/evidence/source-provenance/chromium-ddd1009/build/config/compiler/BUILD.gn`

```text
471:     if (use_lld) {
472:       ldflags += [ "-fuse-ld=lld" ]
473:       if (lld_path != "") {
474:         ldflags += [ "-B" + rebase_path(lld_path, root_build_dir) ]
633:     # Flags added automatically by ChromeOS's custom toolchain that are
634:     # not already added elsewhere in the configuration. Add these here,
635:     # so that we also get them when not building with ChromeOS's toolchain.
636:     ldflags += [
637:       "-Wl,--pack-dyn-relocs=relr",
638:       "-Wl,--no-rosegment",
639:       "-Wl,-z,nostart-stop-gc",
640:     ]
```

## Guarded RELR predicates

`experiments/guarded_relr_image_validation/1245047/raw/local-guarded-relr.patch`

```text
42: +// The development image uses little-endian ARM DSOs with the Tizen glibc
43: +// loader. Decide after --as-needed liveness, before creating dynamic sections.
44: +static void enableArmDefaultRelr(Ctx &ctx, opt::InputArgList &args) {
45: +  if (ctx.arg.emachine != EM_ARM || ctx.arg.ekind != ELF32LEKind ||
46: +      !ctx.arg.shared || ctx.arg.relocatable || ctx.arg.oFormatBinary ||
47: +      ctx.arg.emitRelocs || ctx.arg.cmseImplib || ctx.arg.nmagic ||
48: +      ctx.arg.omagic || ctx.arg.zRodynamic || !ctx.arg.zText ||
49: +      ctx.partitions.size() != 1 || !ctx.arg.sectionStartMap.empty() ||
50: +      !ctx.arg.filterList.empty() || !ctx.arg.auxiliaryList.empty() ||
51: +      args.hasArg(OPT_script, OPT_default_script, OPT_dynamic_linker,
52: +                  OPT_no_dynamic_linker, OPT_pack_dyn_relocs,
53: +                  OPT_use_android_relr_tags, OPT_no_use_android_relr_tags) ||
54: +      ctx.script->hasSectionsCommand || !ctx.script->sectionCommands.empty() ||
55: +      ctx.script->hasPhdrsCommands() || !ctx.script->memoryRegions.empty())
56: +    return;
57: +
58: +  // Leave all explicit packing choices and their precedence to readConfigs.
59: +  if (hasZOption(args, "pack-relative-relocs") ||
60: +      hasZOption(args, "nopack-relative-relocs"))
61: +    return;
62: +
63: +  for (SharedFile *file : ctx.sharedFiles) {
64: +    if (!file->isNeeded || file->soName != "libc.so.6" ||
65: +        !llvm::is_contained(file->dtNeeded, "ld-linux.so.3"))
66: +      continue;
67: +    ArrayRef<ELF32LE::Shdr> sections = file->getELFShdrs<ELF32LE>();
68: +    auto verdef = llvm::find_if(sections, [](const ELF32LE::Shdr &sec) {
69: +      return sec.sh_type == SHT_GNU_verdef;
70: +    });
71: +    if (verdef == sections.end())
72: +      return;
73: +    auto obj = file->getObj<ELF32LE>();
74: +    auto defs = obj.getVersionDefinitions(*verdef);
75: +    if (!defs) {
76: +      consumeError(defs.takeError());
77: +      return;
78: +    }
79: +    for (const object::VerDef &def : *defs)
80: +      if (def.Name == "GLIBC_ABI_DT_RELR" && def.Ndx > VER_NDX_GLOBAL &&
```

## Same Chromium source revision

`experiments/quickbuild_image_validation/p0/raw/icf-unified-source-manifest.xml`

```text
428:   <project name="platform/framework/web/chromium-efl" path="platform/framework/web/chromium-efl" revision="ddd1009452ea79f932dc850582fdaa3e9980effb"/>
```

## Orderfile saved input index

`Orderfile/evidence/source-provenance/build-log-inputs.tsv`

```text
3: M144 older published Unified log	1b79fef9934c2b8e52b16faeebb568063cb65c1a2290631a7a600ee6b89c6667	65355	/home/linhao/lss/LLD_Image_Check/results/2026-12-01-webengine-orderfile/evidence/m144-armv7l.chromium-efl.buildlog.txt
```

## Chromium dynamic tags

`experiments/guarded_relr_image_validation/1245047/samples/candidate/18760-libchromium-impl.so`; command: `readelf -d experiments/guarded_relr_image_validation/1245047/samples/candidate/18760-libchromium-impl.so`

```text
 0x00000001 (NEEDED)                     Shared library: [libc.so.6]
 0x0000000e (SONAME)                     Library soname: [libchromium-impl.so]
```

## Compatible image libc

`experiments/guarded_relr_image_validation/1245047/samples/candidate/1244-libc.so.6`; command: `readelf -dV experiments/guarded_relr_image_validation/1245047/samples/candidate/1244-libc.so.6`

```text
 0x00000001 (NEEDED)                     Shared library: [ld-linux.so.3]
  354:   2 (GLIBC_2.4)    23 (GLIBC_ABI_DT_RELR)      22 (GLIBC_2.39)    2 (GLIBC_2.4)
  0x04b8: Rev: 1  Flags: none  Index: 35  Cnt: 2  Name: GLIBC_ABI_DT_RELR
  000000: Version: 1  File: ld-linux.so.3  Cnt: 3
```
