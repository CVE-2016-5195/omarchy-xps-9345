# Pinned Dell boot and recovery

The Dell path uses the removable ARM64 GRUB loader, an EFI shell, Dell startup scripts and kernel-specific UKIs. A Btrfs snapshot excludes the EFI partition. A generic kernel rebuild loses the special handoff, device tree and unlock hooks. These optional tools separate a complete Omarchy package update from promotion of a new Dell kernel.

## Reference menu

| Position | Path | Purpose |
|---|---|---|
| 1 | XPSDAILY.NSH | Audio, battery and on-demand NPU, with diagnostic login jobs disabled |
| 2 | XPSMAIN.NSH | Previously working audio and battery profile with FastRPC blocked |
| 3 | XPSRESC.NSH | Original kernel, original initramfs and separate saved root with matching modules |
| 4 | XPSHW.NSH | Hardware testing with NPU available |
| 5 | XPSPREV.NSH | Original kernel with both DSP drivers blocked and the current root |
| 6 | XPSBATT.NSH | Earlier audio trial |

The original four profiles remain intact. Position one booted on the reference laptop with the installed Btrfs root and both DSPs attached. Battery reporting, audio routes, FastRPC isolation at login and the update preflight passed. Position three has been verified on disk and still needs its first physical boot. No process automatically starts inference. A failed daily startup should be followed by position two. Use position three for root or module damage. A firmware file browser can also open the mirror at `EFI/DellLinux/bootaa64.efi` or the retained original at `EFI/XPSOriginal/BOOTAA64.EFI` on the reference installation. Keep the external recovery USB and an independent data backup. These local copies share one SSD.

## Building and provisioning

The installer alone does not provision this layout. This is a manual porting checklist for the exact release and [validated hardware profiles](../docs/HARDWARE.md). Keep private inputs, manifests and outputs outside this repository.

1. Record the active loader and compare both GRUB copies. Archive the entire ESP, Dell support directory, fstab, pacman hooks and original module directory with ownership, ACLs and extended attributes. Compare the archive with the live files and record its digest. Test USB recovery before upgrading.
2. From the Btrfs top level, create a separate writable snapshot of the installed `@` root named `@xps-rescue`. It must have its own matching `/usr/lib/modules/7.3.6-47-omarchy`. Change **only the snapshot's** fstab root to `subvol=/@xps-rescue`. Mount the ESP and shared Omarchy boot store read-only there. Block package transactions in recovery with an aborting pre-transaction hook. Home and other separately mounted subvolumes are still shared. Recovery does not undo changes to personal files.
3. Prepare a private tree with the original `XPSBOOT/previous.efi`, the physically tested `XPSBOOT/hwtest.efi`, `XPSPREV.NSH`, `XPSHW.NSH`, current `dell.cfg` and `EFI/BOOT/BOOTAA64.EFI`. Run the following in a regular user shell. The GRUB prefix must contain matching bin and lib/grub/arm64-efi directories.

```sh
python3 -I profiles/test.py
python3 -I profiles/stage.py --input "$PRIVATE/installed" --output "$PRIVATE/new" --grub-prefix "$GRUB_PREFIX"
```

4. Review the menu and verify every chainloader target. The build reproduces the original GRUB binary before building a replacement and compares every UKI section except the intended command-line changes. Preserve original GRUB separately. Publish new images and scripts first, then the menu source and Dell mirror, and the active loader last. Use same-directory temporary files, fsync, atomic rename, byte-for-byte readback and rollback on failure. FAT cannot guarantee atomicity across files during power loss. Never apply the new menu without its matching recovery snapshot.
5. The guard expects root-owned private storage at `/var/lib/xps9345`, mode 0700. Save a complete copy of the original module directory as `original/modules` there. Under `pinned/`, mirror just Dell-controlled EFI files relative to the ESP, including scripts, internal tag, driver files, shell, firmware pairs, images, tcblaunch and all three GRUB copies. Exclude generic systemd and auto-generated Linux entries. Keep `dell.cfg` in `/usr/local/lib/xps9345/`. Inspect all files before inventorying. Run `profiles/inventory.py` with Python isolated mode from a trusted root-owned copy and save the private JSON as `/var/lib/xps9345/pinned.json`. It checks the live and saved modules and compares derived images, root and menu. Never accept a newly generated inventory to silence an unexplained mismatch.
6. Install guard.py and refresh as root-owned executables in `/usr/local/lib/xps9345/`, replacing the legacy refresh only after archiving it. Install pre.hook and post.hook as `/etc/pacman.d/hooks/01-xps9345.hook` and `/etc/pacman.d/hooks/zzzz-xps9345.hook`. Install xps-update in `/usr/local/bin/`. Run `xps-update --check` and `sudo /usr/local/lib/xps9345/guard.py audit`. The preflight expects Omarchy's Btrfs top-level view at `/run/omarchy-boot/top`.

## Updating after boot validation

Run `xps-update` with work saved and AC power connected. It delegates to the full `omarchy update` flow. Decline the reboot prompt until the wrapper has completed its final audit. Check any errors before restarting. No packages are excluded. The pre-hook aborts relevant transactions if the baseline is damaged or space is insufficient. The post-hook can restore the Dell fallback loader from the verified mirror, preserving a displaced file. If the packaged kernel moved to a new release, it restores missing runtime modules under the original version and runs depmod. It does not publish an old package marker or overwrite a conflicting module. It cannot undo a failed package transaction.

The running Dell kernel and its embedded early userspace **remain pinned**. Installing a kernel security update does not put its fixes into use. Promptly port the PAS and handoff modules, review ABI and device tree changes and build a separate candidate for each new kernel. Test unlock, storage, audio, battery, graphics, NPU and recovery manually before promoting it. Never overwrite the original recovery slot to test an upgrade.

The real module set was restored into a disposable filesystem and reindexed. Missing and replaced fallback loaders, a damaged mirror, module conflicts and incorrect boot flags were simulated. Full upgrade, power-loss recovery and rollback on the laptop remain unverified. If a check fails, preserve the current files and use the known-good entry or external recovery environment to compare against the private archive.
