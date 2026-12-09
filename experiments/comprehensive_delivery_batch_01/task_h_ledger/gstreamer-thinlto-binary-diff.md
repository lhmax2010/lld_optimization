# LLVM Binary Difference Report: GStreamer ThinLTO RPM pair

Input SHA-256: `9b20bac600f83e316cf419a46021229f50150ede5a596507dd414b89f5fe9693`.
Rows: 157; numeric pairs: 157; unknown: 0.
Pair status: {'PAIRED': 157}.
Source identity field: {'NOT_RECORDED': 157}.
ELF delta sum over numeric pairs: -107,556 B.

**Non-blocking diagnostic.** Size differences are observations only. Check source, dependency, build input, ABI, runtime and security evidence before causal attribution or promotion.

## Largest decreases

| Path | Package | ELF delta (B) |
|---|---|---:|
| `usr/lib/gstreamer-1.0/libgstadaptivedemux2.so` | gst-plugins-good-1.24.11-42.armv7l.rpm | -4,468 |
| `usr/lib/gstreamer-1.0/libgstrtpmanager.so` | gst-plugins-good-1.24.11-42.armv7l.rpm | -3,520 |
| `usr/lib/gstreamer-1.0/libgstsctp.so` | gst-plugins-bad-1.24.11-42.armv7l.rpm | -3,520 |
| `usr/lib/gstreamer-1.0/libgstcoreelements.so` | gstreamer-1.24.11-42.armv7l.rpm | -2,952 |
| `usr/lib/libgstaudio-1.0.so.0.2411.0` | gst-plugins-base-1.24.11-42.armv7l.rpm | -2,924 |
| `usr/lib/gstreamer-1.0/libgstmatroska.so` | gst-plugins-good-1.24.11-42.armv7l.rpm | -2,884 |
| `usr/lib/gstreamer-1.0/libgstaudioparsers.so` | gst-plugins-good-1.24.11-42.armv7l.rpm | -2,792 |
| `usr/lib/gstreamer-1.0/libgstaudiofx.so` | gst-plugins-good-1.24.11-42.armv7l.rpm | -2,788 |
| `usr/lib/gstreamer-1.0/libgstmpegtsmux.so` | gst-plugins-bad-1.24.11-42.armv7l.rpm | -2,564 |
| `usr/lib/gstreamer-1.0/libgstlibav.so` | gst-libav-1.24.11-42.armv7l.rpm | -2,508 |
| `usr/lib/gstreamer-1.0/libgsttypefindfunctions.so` | gst-plugins-base-1.24.11-42.armv7l.rpm | -2,328 |
| `usr/lib/gstreamer-1.0/libgstvideo4linux2.so` | gst-plugins-good-v4l2-1.24.11-42.armv7l.rpm | -2,264 |
| `usr/lib/gstreamer-1.0/libgstvideotestsrc.so` | gst-plugins-base-1.24.11-42.armv7l.rpm | -2,244 |
| `usr/lib/gstreamer-1.0/libgstflv.so` | gst-plugins-good-1.24.11-42.armv7l.rpm | -2,208 |
| `usr/lib/gstreamer-1.0/libgstopus.so` | gst-plugins-base-1.24.11-42.armv7l.rpm | -2,160 |

## Largest increases

| Path | Package | ELF delta (B) |
|---|---|---:|
| `usr/lib/libges-1.0.so.0.2411.0` | gst-editing-services-1.24.11-42.armv7l.rpm | +19,392 |
| `usr/lib/libgstreamer-1.0.so.0.2411.0` | gstreamer-1.24.11-42.armv7l.rpm | +6,796 |
| `usr/lib/gstreamer-1.0/libgstisomp4.so` | gst-plugins-good-1.24.11-42.armv7l.rpm | +720 |
| `usr/lib/gstreamer-1.0/libgstaes.so` | gst-plugins-bad-1.24.11-42.armv7l.rpm | +208 |
| `usr/lib/gstreamer-1.0/libgstdtls.so` | gst-plugins-bad-1.24.11-42.armv7l.rpm | +112 |
| `usr/lib/libgstwayland-1.0.so.0.2411.0` | gst-plugins-bad-1.24.11-42.armv7l.rpm | +108 |
| `usr/lib/libgstcheck-1.0.so.0.2411.0` | gstreamer-1.24.11-42.armv7l.rpm | +56 |
| `usr/lib/libgstsdp-1.0.so.0.2411.0` | gst-plugins-base-1.24.11-42.armv7l.rpm | +32 |
