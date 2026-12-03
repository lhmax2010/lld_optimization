# Paired ELF improvements and regressions

Values are measured across different Base snapshots and therefore are observational, not pure causal estimates.
Runtime rootfs includes unique ELF inode/content entries; boot copies are in all-image-summary.json.

## ICF versus 1246357

### ELF reduction TOP 30

| Path | Package | ELF Δ B | .text Δ B | Relocations Δ B | Pair |
|---|---|---:|---:|---:|---|
| `/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so` | lightweight-web-engine-profile_common.armv7l | -748952 | -316652 | -36480 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libusd_usd.so` | openusd.armv7l | -351392 | -198664 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-csharp-binder.so.3.0.0` | dali3-csharp-binder.armv7l | -261728 | -184 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-ui-foundation.so.3.0.0` | dali3-ui-foundation.armv7l | -225776 | -59784 | -8 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so` | coreclr.armv7l | -187112 | -73544 | -600 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-adaptor.so.3.0.0` | dali3-adaptor.armv7l | -154880 | -65756 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-core.so.3.0.0` | dali3.armv7l | -151632 | -84780 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libgrpc.so.51.0.0` | libgrpc.armv7l | -142880 | -22224 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libopencv_dnn.so.4.7.0` | opencv.armv7l | -118528 | -82736 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libusd_sdf.so` | openusd.armv7l | -117184 | -22424 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libmscordbi.so` | coreclr.armv7l | -113036 | -78520 | -328 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libprotobuf.so.33.1.0` | protobuf.armv7l | -110144 | -78156 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libgrpc_unsecure.so.51.0.0` | libgrpc.armv7l | -102352 | -16528 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-toolkit.so.3.0.0` | dali3-toolkit.armv7l | -100632 | -41160 | -16 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libopencv_imgproc.so.4.7.0` | opencv.armv7l | -87232 | -72544 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libmscordaccore.so` | coreclr.armv7l | -81608 | -36840 | -64 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libclrjit.so` | coreclr.armv7l | -78976 | -40328 | -16 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libclrgc.so` | coreclr.armv7l | -73712 | -55672 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/bin/key-manager` | key-manager.armv7l | -61168 | -49956 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/apps/org.tizen.aurum-bootstrap/bin/aurum-bootstrap` | aurum-bootstrap.armv7l | -57408 | -36236 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/spa-0.2/alsa/libspa-alsa.so` | pipewire-libs.armv7l | -54800 | -52760 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libharfbuzz-subset.so.0.60822.0` | libharfbuzz.armv7l | -54016 | -53504 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-bullet3.so.3.2.5` | dali3-physics-3d.armv7l | -53584 | -38040 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libamd.so.1.82.20` | amd.armv7l | -53328 | -41316 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/pipewire-0.3/libpipewire-module-session-manager.so` | pipewire-libs.armv7l | -51472 | -49344 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libpipewire-0.3.so.0.1600.0` | pipewire-libs.armv7l | -49572 | -47344 | -40 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-scene3d.so` | dali3-scene3d.armv7l | -49408 | -30932 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libopencv_flann.so.4.7.0` | opencv.armv7l | -44032 | -35996 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libzint.so.2.6.7` | zint.armv7l | -39936 | -320 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/tizen-extensions-crosswalk/common/libtizen_ml.so` | webapi-plugins-profile_common.armv7l | -39072 | -29368 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |

### Dynamic relocation reduction TOP 30

| Path | Package | ELF Δ B | .text Δ B | Relocations Δ B | Pair |
|---|---|---:|---:|---:|---|
| `/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so` | lightweight-web-engine-profile_common.armv7l | -748952 | -316652 | -36480 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libopencv_xfeatures2d.so.4.7.0` | opencv.armv7l | -11040 | -4764 | -2208 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libopencv_features2d.so.4.7.0` | opencv.armv7l | -7544 | -4020 | -1224 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so` | coreclr.armv7l | -187112 | -73544 | -600 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libopencv_tracking.so.4.7.0` | opencv.armv7l | -8400 | -5996 | -528 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libmscordbi.so` | coreclr.armv7l | -113036 | -78520 | -328 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libopencv_face.so.4.7.0` | opencv.armv7l | -5540 | -3904 | -304 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libthorvg.so.1.1.0` | thorvg.armv7l | -7228 | -6668 | -280 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libopencv_calib3d.so.4.7.0` | opencv.armv7l | -26040 | -20840 | -136 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libinference-engine-tflite.so` | inference-engine-tflite.armv7l | -33056 | 0 | -96 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/nnstreamer/filters/libnnstreamer_filter_tensorflow2-lite.so` | nnstreamer-tensorflow2-lite.armv7l | -32832 | 0 | -96 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/corerun` | coreclr.armv7l | -4496 | -2504 | -96 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libmscordaccore.so` | coreclr.armv7l | -81608 | -36840 | -64 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/SOS/linux-arm/libsos.so` | coreclr-diagnostics.armv7l | -10684 | -2692 | -56 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/ildasm` | coreclr.armv7l | -22548 | -5212 | -56 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/bin/connman-vpnd` | connman-connman-vpnd.armv7l | -544 | -272 | -48 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/bin/connmand` | connman.armv7l | -832 | -496 | -48 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/ilasm` | coreclr.armv7l | -28732 | -10432 | -48 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/esd/mod/libesd-mod-group.so` | esd-mod-group.armv7l | -2352 | 0 | -48 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libpipewire-0.3.so.0.1600.0` | pipewire-libs.armv7l | -49572 | -47344 | -40 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/gstreamer-1.0/libgstvideo4linux2.so` | gst-plugins-good-v4l2.armv7l | -48 | 0 | -32 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libonert_core.so` | nnfw.armv7l | -29952 | -3760 | -32 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/createdump` | coreclr.armv7l | -1416 | -472 | -32 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libdnetmemoryenum.so` | coreclr.armv7l | -1336 | -392 | -32 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-toolkit.so.3.0.0` | dali3-toolkit.armv7l | -100632 | -41160 | -16 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libclrjit.so` | coreclr.armv7l | -78976 | -40328 | -16 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-ui-foundation.so.3.0.0` | dali3-ui-foundation.armv7l | -225776 | -59784 | -8 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |

### ELF increase TOP 30

| Path | Package | ELF Δ B | .text Δ B | Relocations Δ B | Pair |
|---|---|---:|---:|---:|---|
| `/usr/lib/libcrypto.so.3` | libopenssl3.armv7l | 11952 | 344 | 0 | RPM_VERSION_CHANGED |
| `/usr/bin/openssl` | openssl3.armv7l | 8488 | 852 | 0 | RPM_VERSION_CHANGED |
| `/usr/lib/libxml2.so.16.1.1` | libxml2.armv7l | 6180 | 1584 | 0 | RPM_VERSION_CHANGED |
| `/usr/lib/librpm.so.3.1.0` | rpm.armv7l | 2196 | 0 | 0 | RPM_VERSION_CHANGED |
| `/usr/bin/acpi` | toybox.armv7l | 2104 | 384 | 0 | RPM_VERSION_CHANGED |
| `/usr/lib/libcrypto.so.1.1` | libopenssl11.armv7l | 1336 | 260 | 0 | RPM_VERSION_CHANGED |
| `/usr/bin/gnu_sed` | sed.armv7l | 736 | 96 | 0 | RPM_VERSION_CHANGED |
| `/usr/sbin/nologin` | util-linux.armv7l | 412 | 0 | 0 | RPM_VERSION_CHANGED |
| `/usr/bin/unzip` | unzip.armv7l | 208 | 0 | 0 | RPM_VERSION_CHANGED |
| `/usr/lib/debug/lib/ld-linux.so.3.debug` | tizen-debug.armv7l | 4 | 0 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/debug/lib/libc.so.6.debug` | tizen-debug.armv7l | 4 | 0 | 0 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |

## RELR versus 1246357

### ELF reduction TOP 30

| Path | Package | ELF Δ B | .text Δ B | Relocations Δ B | Pair |
|---|---|---:|---:|---:|---|
| `/usr/lib/libgeocoding.so.7.0` | libphonenumber.armv7l | -3048140 | 0 | -3048248 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so` | lightweight-web-engine-profile_common.armv7l | -1233888 | 0 | -1233988 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so` | coreclr.armv7l | -158784 | 0 | -158892 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libelementary.so.1.25.1` | elementary.armv7l | -85884 | 0 | -85996 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libelementary.so.1.25.100` | elementary-tizen.armv7l | -85756 | 0 | -85864 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libopencv_dnn.so.4.7.0` | opencv.armv7l | -81216 | 0 | -81328 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libpipewire-0.3.so.0.1600.0` | pipewire-libs.armv7l | -69772 | 0 | -69876 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libavcodec.so.62.11.100` | libavcodec.armv7l | -62332 | 0 | -62452 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libopencv_imgproc.so.4.7.0` | opencv.armv7l | -60012 | 0 | -60124 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-toolkit.so.3.0.0` | dali3-toolkit.armv7l | -55056 | 0 | -55152 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclrtraceptprovider.so` | coreclr.armv7l | -53980 | 0 | -54080 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-ui-foundation.so.3.0.0` | dali3-ui-foundation.armv7l | -48624 | 0 | -48724 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-core.so.3.0.0` | dali3.armv7l | -48032 | 0 | -48144 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libgrpc.so.51.0.0` | libgrpc.armv7l | -47616 | 0 | -47668 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libmscordaccore.so` | coreclr.armv7l | -45740 | 0 | -45848 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/librive_tizen.so.0.2.0` | rive-tizen.armv7l | -38464 | 0 | -38568 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libscim_imengine.so.8.2.3` | isf.armv7l | -33564 | 0 | -33668 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libmscordbi.so` | coreclr.armv7l | -33260 | 0 | -33364 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-adaptor.so.3.0.0` | dali3-adaptor.armv7l | -31344 | 0 | -31448 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libevas.so.1.25.1` | evas.armv7l | -29004 | 0 | -29108 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-bullet3.so.3.2.5` | dali3-physics-3d.armv7l | -28012 | 0 | -28108 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libCOREGL.so.4.0` | coregl.armv7l | -26924 | 0 | -27024 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libgrpc_unsecure.so.51.0.0` | libgrpc.armv7l | -25984 | 0 | -26036 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/bin/armv7l-tizen-linux-gnueabi-pkg-config` | pkg-config.armv7l | -24620 | -1036 | 0 | RPM_VERSION_CHANGED |
| `/usr/lib/spa-0.2/alsa/libspa-alsa.so` | pipewire-libs.armv7l | -23328 | 0 | -23432 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/spa-0.2/audioconvert/libspa-audioconvert.so` | pipewire-libs.armv7l | -22304 | 0 | -22416 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/scim-1.0/1.4.0/IMEngine/ise-engine-anthy.so` | ise-engine-anthy.armv7l | -21292 | 0 | -21396 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libopencv_core.so.4.7.0` | opencv.armv7l | -21052 | 0 | -21172 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libSDL2-2.0.so.0.14.0` | SDL2.armv7l | -20940 | 0 | -21044 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-ui-components.so.3.0.0` | dali3-ui-components.armv7l | -20892 | 0 | -20984 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |

### Dynamic relocation reduction TOP 30

| Path | Package | ELF Δ B | .text Δ B | Relocations Δ B | Pair |
|---|---|---:|---:|---:|---|
| `/usr/lib/libgeocoding.so.7.0` | libphonenumber.armv7l | -3048140 | 0 | -3048248 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so` | lightweight-web-engine-profile_common.armv7l | -1233888 | 0 | -1233988 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so` | coreclr.armv7l | -158784 | 0 | -158892 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libelementary.so.1.25.1` | elementary.armv7l | -85884 | 0 | -85996 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libelementary.so.1.25.100` | elementary-tizen.armv7l | -85756 | 0 | -85864 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libopencv_dnn.so.4.7.0` | opencv.armv7l | -81216 | 0 | -81328 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libpipewire-0.3.so.0.1600.0` | pipewire-libs.armv7l | -69772 | 0 | -69876 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libavcodec.so.62.11.100` | libavcodec.armv7l | -62332 | 0 | -62452 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libopencv_imgproc.so.4.7.0` | opencv.armv7l | -60012 | 0 | -60124 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-toolkit.so.3.0.0` | dali3-toolkit.armv7l | -55056 | 0 | -55152 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclrtraceptprovider.so` | coreclr.armv7l | -53980 | 0 | -54080 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-ui-foundation.so.3.0.0` | dali3-ui-foundation.armv7l | -48624 | 0 | -48724 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-core.so.3.0.0` | dali3.armv7l | -48032 | 0 | -48144 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libgrpc.so.51.0.0` | libgrpc.armv7l | -47616 | 0 | -47668 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libmscordaccore.so` | coreclr.armv7l | -45740 | 0 | -45848 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/librive_tizen.so.0.2.0` | rive-tizen.armv7l | -38464 | 0 | -38568 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libscim_imengine.so.8.2.3` | isf.armv7l | -33564 | 0 | -33668 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libmscordbi.so` | coreclr.armv7l | -33260 | 0 | -33364 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-adaptor.so.3.0.0` | dali3-adaptor.armv7l | -31344 | 0 | -31448 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libevas.so.1.25.1` | evas.armv7l | -29004 | 0 | -29108 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-bullet3.so.3.2.5` | dali3-physics-3d.armv7l | -28012 | 0 | -28108 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libCOREGL.so.4.0` | coregl.armv7l | -26924 | 0 | -27024 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libgrpc_unsecure.so.51.0.0` | libgrpc.armv7l | -25984 | 0 | -26036 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/spa-0.2/alsa/libspa-alsa.so` | pipewire-libs.armv7l | -23328 | 0 | -23432 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/spa-0.2/audioconvert/libspa-audioconvert.so` | pipewire-libs.armv7l | -22304 | 0 | -22416 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/scim-1.0/1.4.0/IMEngine/ise-engine-anthy.so` | ise-engine-anthy.armv7l | -21292 | 0 | -21396 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libopencv_core.so.4.7.0` | opencv.armv7l | -21052 | 0 | -21172 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libSDL2-2.0.so.0.14.0` | SDL2.armv7l | -20940 | 0 | -21044 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libdali3-ui-components.so.3.0.0` | dali3-ui-components.armv7l | -20892 | 0 | -20984 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libmtp.so.9.3.0` | libmtp.armv7l | -20028 | 0 | -20128 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |

### ELF increase TOP 30

| Path | Package | ELF Δ B | .text Δ B | Relocations Δ B | Pair |
|---|---|---:|---:|---:|---|
| `/usr/lib/libcrypto.so.3` | libopenssl3.armv7l | 11952 | 344 | 0 | RPM_VERSION_CHANGED |
| `/usr/bin/openssl` | openssl3.armv7l | 8488 | 852 | 0 | RPM_VERSION_CHANGED |
| `/usr/lib/libxml2.so.16.1.1` | libxml2.armv7l | 6180 | 1584 | 0 | RPM_VERSION_CHANGED |
| `/usr/lib/librpm.so.3.1.0` | rpm.armv7l | 2196 | 0 | 0 | RPM_VERSION_CHANGED |
| `/usr/bin/acpi` | toybox.armv7l | 2104 | 384 | 0 | RPM_VERSION_CHANGED |
| `/usr/lib/libcrypto.so.1.1` | libopenssl11.armv7l | 1336 | 260 | 0 | RPM_VERSION_CHANGED |
| `/usr/bin/gnu_sed` | sed.armv7l | 736 | 96 | 0 | RPM_VERSION_CHANGED |
| `/usr/sbin/nologin` | util-linux.armv7l | 412 | 0 | 0 | RPM_VERSION_CHANGED |
| `/usr/bin/unzip` | unzip.armv7l | 208 | 0 | 0 | RPM_VERSION_CHANGED |
| `/etc/package-manager/backendlib/libtpk.so` | tpk-installer.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/etc/package-manager/parserlib/category/libcapi-ui-sticker-parser.so` | capi-ui-sticker.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/etc/package-manager/parserlib/liblaunchpad-parser.so` | launchpad.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/etc/package-manager/parserlib/metadata/libcapi-ui-sticker-parser.so` | capi-ui-sticker.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/etc/package-manager/parserlib/metadata/libeventsystem-plugin.so` | eventsystem.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/etc/package-manager/parserlib/metadata/libma_assistant_parser.so` | multi-assistant.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/etc/package-manager/parserlib/metadata/libprefer_nuget_cache_plugin.so` | dotnet-launcher.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/apps/org.tizen.action-framework.platform-actions/lib/libaction-wifi.so` | org.tizen.action-framework.platform-actions.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/GraphicsMagick-1.3.45/modules-Q8/coders/meta.so` | GraphicsMagick.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/GraphicsMagick-1.3.45/modules-Q8/coders/wbmp.so` | GraphicsMagick.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/cynara/plugin/client/libaskuser-plugin-client.so` | askuser-notification.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/elementary/modules/clock_input_spinner/v-1.25/module.so` | efl-modules-profile_common.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/elementary/modules/copypasteUI_ctxpopup/v-1.25/module.so` | elementary.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/hal/libhal-api-location.so.0.1.0` | hal-api-location.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/hal/libhal-api-nfc.so.0.1.0` | hal-api-nfc.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/hal/libhal-api-power.so.0.1.0` | hal-api-power.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libapp2sd.so.0.8.2` | app2sd-plugin.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libbase-utils-i18n.so.3.1.5` | capi-base-utils.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libcapi-content-mime-type.so.0.1.9` | capi-content-mime-type.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libcapi-media-radio.so.0.1.21` | capi-media-radio.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
| `/usr/lib/libcapi-media-screen-mirroring.so.0.5.1` | capi-media-screen-mirroring.armv7l | 100 | 0 | -12 | SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS |
