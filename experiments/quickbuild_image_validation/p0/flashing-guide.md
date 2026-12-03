# Controlled RPi4 image deployment guide — preparation only

**No device was connected or flashed during this analysis.** This document is a pre-deployment checklist; it does not authorize a write.

1. Obtain explicit approval naming the RPi4, removable-media device, target image and maintenance window. Reserve the device so no other experiment runs. Identify the storage target by model, serial and capacity, and independently confirm it is not a host or project disk.
2. Acquire the matching boot/kernel/RPi4 artifact for each headed ARMv7l rootfs archive. The published headed archive alone is insufficient to establish the exact running kernel. Freeze official archive and boot-artifact SHA-256, package manifest and partition/image recipe. Check RPi4 board revision, storage layout and rollback compatibility.
3. Make and verify a bootable Baseline backup and a recovery path before any write. Use separate removable media where possible. Plan the next boot test and rollback with a human at the console; never overwrite system shared libraries in place.
4. A deployment operator should use the Tizen-supported image writer procedure for the confirmed media and image format. Record exact command and target path in the device-run log **before** execution; perform a read-back checksum and boot identity check afterward. This analysis intentionally provides no generic `dd` command or guessed block-device path.
5. After boot, verify `/proc/cmdline`, kernel, glibc/loader hashes, installed RPM manifest and target ELF hash against the frozen artifact. If any mismatch or loader failure occurs, stop and restore Baseline media. Do not alter governor, mount options, Smack/SELinux policy, systemd services or cache state for this pilot.
6. Execute `device-validation-plan.md` only within the approved window. In the Baseline leg, gather the G0 idle `/proc` samples; then perform ICF and RELR legs only after safe identity and recovery checks. Restore the agreed final image and verify services/identity before releasing the device.

The current baseline is not patch-parent matched, so image-level attribution remains exploratory even if all three boot successfully. Request a matched parent-only image before formal release decisions.
