# `.26` read-only admission transcript, 2026-12-08

Only `192.168.108.26:26101` was targeted. The pre-existing SDB list showed only `.13`; no command was sent to it.

1. `sdb connect 192.168.108.26:26101`: exit 0, `connected`. The next explicit `sdb -s 192.168.108.26:26101 shell ...` failed immediately: `error: target not found` / `serial number ... wrong` (exit 1).
2. `sdb connect ... && sdb -s ... shell 'id; uname -m; cat /proc/loadavg'`: exit 0; owner UID 5001, `armv7l`, load average `0.00 0.02 0.00`. The next explicit timeseries shell again failed `target not found` (exit 1).
3. `sdb connect ...` immediately afterward: `failed to connect` (exit 1).
4. `ping -n -c 3 -W 1 192.168.108.26`: 3/3 replies in 2.082 s; RTT min/avg/max 0.415/0.458/0.538 ms. This short ICMP result does not establish SDB stability.
5. `sdb connect ... && sdb -s ... shell 'for i in 1 2 3; do ...; sleep 5; done'`: exit 0. Raw kernel counters and readings follow. Every line was read via owner SDB; no configuration was changed.

```text
SAMPLE=1
loadavg 1.07 0.97 0.53 3/416 4901
cpu0 5704 8 2580 34828 213 0 5 0 0 0
cpu1 18148 12 5226 19936 183 0 0 0 0 0
cpu2 10002 13 3360 29821 257 0 0 0 0 0
cpu3 952 3 1600 40570 266 0 0 0 0 0
temperature_mC 39920
eth0_carrier_changes 23
SAMPLE=2
loadavg 1.07 0.97 0.53 2/415 4960
cpu0 5706 8 2589 35321 213 0 5 0 0 0
cpu1 18543 12 5334 19936 183 0 0 0 0 0
cpu2 10006 13 3379 30303 257 0 0 0 0 0
cpu3 954 3 1616 41056 266 0 0 0 0 0
temperature_mC 38946
eth0_carrier_changes 23
SAMPLE=3
loadavg 1.06 0.98 0.53 3/415 4996
cpu0 5709 9 2608 35797 213 0 0 0 0 0
cpu1 18929 12 5433 19954 183 0 0 0 0 0
cpu2 10009 13 3388 30791 257 0 0 0 0 0
cpu3 957 3 1627 41546 266 0 0 0 0 0
temperature_mC 39433
eth0_carrier_changes 23
```

6. A further explicit read-only identity command returned owner UID 5001, `Linux ... 6.12.80-arm-rpi4-v7l ... armv7l`, `Tizen11.0/Unified 11.0.0`, build ID `tizen-unified-toolchain_20261203.094314_tizen-headed-armv7l`. `/lib/ld-linux.so.3` SHA-256 `d7039e125c02fc92c2432474ff50c9f5eb487be08bda8013035677b8803bfe63`; `/lib/libc.so.6` SHA-256 `c81b7a9460550c3715e6ffdfd490b1afdb43fa7a4a12244fd1c9833c00d9fe97`.
7. An additional owner `top -b -n 1` read showed load average `1.09 1.00 0.56` and `%Cpu2 ... 100`; that sample was instantaneous. `ps` visibility did not identify a reliable owner for the busy core. No process was stopped.
8. `sdb disconnect 192.168.108.26:26101` reported `remote target ... not connected`; the transient SDB session had already disappeared.

The attempted first timeseries redirect produced an empty local file because SDB rejected the target before running the remote command. It is excluded from evidence. No device-side file or process was created.
