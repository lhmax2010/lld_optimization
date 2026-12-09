# LLVM Binary Difference Report: Guarded RELR matched-source image pair

Input SHA-256: `1d0e77bc6b9547288b466fc916214496711c2b67a0373dd7f4117625bde6bec6`.
Rows: 2838; numeric pairs: 2838; unknown: 0.
Pair status: {'SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS': 2838}.
Source identity field: {'True': 2838}.
ELF delta sum over numeric pairs: -6,783,840 B.

**Non-blocking diagnostic.** Size differences are observations only. Check source, dependency, build input, ABI, runtime and security evidence before causal attribution or promotion.

## Largest decreases

| Path | Package | ELF delta (B) |
|---|---|---:|
| `/usr/lib/libgeocoding.so.7.0` | libphonenumber.armv7l | -3,048,140 |
| `/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so` | lightweight-web-engine-profile_common.armv7l | -1,233,888 |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so` | coreclr.armv7l | -158,784 |
| `/usr/lib/libelementary.so.1.25.1` | elementary.armv7l | -85,884 |
| `/usr/lib/libelementary.so.1.25.100` | elementary-tizen.armv7l | -85,756 |
| `/usr/lib/libopencv_dnn.so.4.7.0` | opencv.armv7l | -81,216 |
| `/usr/lib/libpipewire-0.3.so.0.1600.0` | pipewire-libs.armv7l | -69,772 |
| `/usr/lib/libavcodec.so.62.11.100` | libavcodec.armv7l | -62,332 |
| `/usr/lib/libopencv_imgproc.so.4.7.0` | opencv.armv7l | -60,012 |
| `/usr/lib/libdali3-toolkit.so.3.0.0` | dali3-toolkit.armv7l | -55,056 |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclrtraceptprovider.so` | coreclr.armv7l | -53,980 |
| `/usr/lib/libdali3-ui-foundation.so.3.0.0` | dali3-ui-foundation.armv7l | -48,624 |
| `/usr/lib/libdali3-core.so.3.0.0` | dali3.armv7l | -48,032 |
| `/usr/lib/libgrpc.so.51.0.0` | libgrpc.armv7l | -47,616 |
| `/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libmscordaccore.so` | coreclr.armv7l | -45,740 |

## Largest increases

| Path | Package | ELF delta (B) |
|---|---|---:|
| `/etc/package-manager/backendlib/libtpk.so` | tpk-installer.armv7l | +100 |
| `/etc/package-manager/parserlib/category/libcapi-ui-sticker-parser.so` | capi-ui-sticker.armv7l | +100 |
| `/etc/package-manager/parserlib/liblaunchpad-parser.so` | launchpad.armv7l | +100 |
| `/etc/package-manager/parserlib/metadata/libcapi-ui-sticker-parser.so` | capi-ui-sticker.armv7l | +100 |
| `/etc/package-manager/parserlib/metadata/libeventsystem-plugin.so` | eventsystem.armv7l | +100 |
| `/etc/package-manager/parserlib/metadata/libma_assistant_parser.so` | multi-assistant.armv7l | +100 |
| `/etc/package-manager/parserlib/metadata/libprefer_nuget_cache_plugin.so` | dotnet-launcher.armv7l | +100 |
| `/usr/apps/org.tizen.action-framework.platform-actions/lib/libaction-wifi.so` | org.tizen.action-framework.platform-actions.armv7l | +100 |
| `/usr/lib/GraphicsMagick-1.3.45/modules-Q8/coders/meta.so` | GraphicsMagick.armv7l | +100 |
| `/usr/lib/GraphicsMagick-1.3.45/modules-Q8/coders/wbmp.so` | GraphicsMagick.armv7l | +100 |
| `/usr/lib/cynara/plugin/client/libaskuser-plugin-client.so` | askuser-notification.armv7l | +100 |
| `/usr/lib/elementary/modules/clock_input_spinner/v-1.25/module.so` | efl-modules-profile_common.armv7l | +100 |
| `/usr/lib/elementary/modules/copypasteUI_ctxpopup/v-1.25/module.so` | elementary.armv7l | +100 |
| `/usr/lib/hal/libhal-api-location.so.0.1.0` | hal-api-location.armv7l | +100 |
| `/usr/lib/hal/libhal-api-nfc.so.0.1.0` | hal-api-nfc.armv7l | +100 |
