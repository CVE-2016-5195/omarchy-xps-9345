# First boot on the XPS 13 9345

Record results locally. Mark each item **passed**, **failed**, **detected only** or **untested**. Do not include passwords, network names, device IDs or unedited logs in public issues.

1. With the USB removed, check that the internal boot menu appears and that the built-in keyboard unlocks the encrypted drive. Keep the USB available for recovery.
2. Verify the installed root, EFI mount, memory, CPU count and early messages before changing packages. These are local inspection commands.

   ~~~sh
   uname -r
   findmnt /
   findmnt /boot
   lsblk -o NAME,TYPE,SIZE,FSTYPE,MOUNTPOINTS
   free -h
   nproc --all
   sudo dmesg | grep -Ei 'started at EL|arm-smmu|soft lockup'
   systemctl --failed
   timedatectl
   ~~~

   Expect Btrfs subvolume @ inside an encrypted mapping on partition 2, FAT on partition 1 at /boot, 12 CPUs, about 62 GiB visible and EL2. An overlay root indicates a live session. Investigate missing memory, repeated IOMMU faults, lockups or storage errors before upgrading.
3. Check date, time synchronization, package signature verification and account privileges. Keep the default signature checks. Review first-login automation from your own media.
4. In one session exercise keyboard, touchpad, touch, brightness, graphics acceleration, Wi-Fi association and browsing, Bluetooth pairing, webcam, audio playback and capture, battery level and AC status. Check actual operation as well as detection. Use headphones at low volume first. Save work before a separate suspend/resume and full shutdown test. Check the power lights after the display goes dark.
5. Before updating, save the EFI partition and matching kernel modules externally. Inspect the Dell refresh hook and /usr/local/lib/xps9345. Confirm the normal and previous boot entries refer to usable kernels. The previous image may require its matching modules. Retain the recovery USB during updates.

If boot fails, try the previous Dell entry or the USB's **Boot installed Omarchy via USB**. The **Recover an existing Omarchy installation (read-only)** option opens the encrypted root and EFI partition under /mnt. Do not repeat the erase to solve a boot problem.

## Battery and built-in audio

If battery data is unavailable and ALSA finds no sound card, check the normal profile's DSP block. The source repository includes an optional experiment in `adsp/README.md` for the pinned EL2 setup. It requires a separate private image. Keep the working boot entry and recovery media available.

## Hardware and update follow-up

See [the reference machine](docs/HARDWARE.md) for automatic ADSP attachment, disk unlock, fingerprint, GPU and experimental NPU results. Check [the Dell update safeguards](profiles/README.md) before upgrading. An ordinary root snapshot excludes the EFI partition. The original installer alone does not install these optional profiles or update guards.
