# Install, cancel or recover

**Before starting**, check your independent backup and Windows recovery media, connect AC power, disconnect unrelated storage and keep the USB attached. Keep your saved Omarchy disk password accessible independently. This is a whole-disk replacement.

## Walkthrough

1. Use F12 to choose the USB. Select **Dell XPS 13 - Install or recover Omarchy 64 GB**. Other installer entries have their own behavior and may skip the Dell checks.
2. Select **Set up Omarchy**. The protected console starts with the SSD read-only.
3. Check local time against your phone. Use **Left / Right** to select a field and **Up / Down** to change it. Press **Enter** to run checks, or **Esc** to return. A stale firmware clock may make the USB build time appear as an initial estimate.
4. Wait for the media, keyring and boot image checks. They can take several minutes. If a check fails, keep the exact error private until you have removed any identifiers.
5. **Verify the saved disk password twice.** The German console shows each entry while you type. Keep the screen private. Enter clears the current entry. Both entries must match each other and the saved value. A blank entry returns to the menu. A mismatch between entries asks for both again. Three matching pairs with the wrong saved value stop the session. This step changes no password.
6. **Keep Windows** is the default final choice. During a rehearsal, press Enter here and check that you return to the menu. For a real installation, verify the displayed SSD and backup again. Selecting **Erase the entire Samsung SSD and install Omarchy** and pressing **Enter** authorizes deletion of Windows, recovery and all other data on the drive.
7. Leave the charger and USB connected until **OMARCHY INSTALLED**. The underlying OS installer can finish before the Dell boot files are ready. If a failure occurs after approval, the disk may already have changed. Stop and use recovery. Do not retry the erase.
8. Select **Restart** and remove the stick at the Dell logo. Boot the internal disk. Select **Omarchy - Dell XPS 13 9345 (64 GB)** and unlock it with your disk password. Follow [the installed checks](../POSTINSTALL.md).

## Recovery paths

| Symptom | Next step |
|---|---|
| Old text-only date prompt | Check that the selected GRUB entry points to the rebuilt setup image. Verify the four private build checksums on the USB. |
| Disk or layout mismatch | Stop. Inspect the disk in a trusted environment. After a successful install the original Windows layout check should fail. Use recovery instead. |
| Internal boot entry missing | Try F12 and the internal UEFI disk. The Dell loader is under /EFI/DellLinux/bootaa64.efi with a fallback under /EFI/BOOT/BOOTAA64.EFI. |
| Internal GRUB unavailable | Use **Dell XPS 13 - Boot installed Omarchy via USB**. The SSD must already contain the Dell boot image. |
| Update broke startup | Try **Omarchy - Previous Dell kernel**. The previous kernel may require matching modules. |
| Need files off the installed disk | Choose **Install or recover Omarchy 64 GB**, then **Recover an existing Omarchy installation (read-only)**. Unlock partition 2. Inspect the root at /mnt and EFI at /mnt/boot. Type exit when done. |
| Black screen on shutdown | Power-off remains unresolved. Monitor indicator lights. Avoid interrupting disk writes or installation. |

Keep the recovery console local. The USB may contain plaintext credentials and account automation. Do not publish the disk, log files, unredacted photos or the private build.
