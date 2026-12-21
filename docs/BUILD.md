# Build a private installer

This is an overlay for an existing, working Omarchy Qualcomm ARM64 live USB. It cannot turn a blank stick or the x86-64 edition into the supported media. No part of the build writes to an SSD or deploys files automatically.

## 1. Check the source

Use Linux with Python 3.11 or newer, time zone data including Europe/Berlin, Bash, a POSIX shell and GRUB's grub-script-check. Building also uses Python pefile, ukify, the ARM64 systemd EFI stub, dtc and fdtoverlay. The reference build used an ARM64 Linux environment, systemd tools 255.4 and device tree compiler 1.7.0. Keep the build clock correct. The live clock picker uses the build time when the laptop clock is far behind.

From the project directory, run the following without root privileges.

~~~sh
sha256sum -c SHA256SUMS
python3 -B test.py
python3 -B build.py --help
~~~

The tests use temporary JSON fixtures, simulated disks and a pseudo-terminal. They exercise shell syntax, media binding, partition guards, time changes, visible password entry, retries, cancellation and explicit approval. No real answer files are needed.

## 2. Supply private inputs

Keep all of the following **outside the repository**. The builder checks known component hashes in [build.py](../build.py). Obtain the matching components from their maintainers or your own authorized distribution. Independently validate the provenance of each one. The local checksums only identify a particular build.

| Required input | Expected origin or contents |
|---|---|
| Bootable FAT32 media | Working Dell-compatible Omarchy Qualcomm ARM64 GRUB media for the pinned kernel. The marker is `boot/2026-12-02-14-04-47-00.uuid`. Keep a safe live option as default. |
| Kernel and initramfs | `arch/boot/aarch64/vmlinuz-linux-omarchy` and `arch/boot/aarch64/initramfs-linux-omarchy-qcom.img` |
| Live files | `arch/aarch64/` containing `airootfs.sfs`, `airootfs.sha512`, `omarchy-root.sfs`, `omarchy-root.sfs.sha256` and `omarchy-layer.aarch64-qualcomm.tar.zst`. Retain the original offline packages, keys and installer tools. |
| Boot dependencies | Compatible previously tested `EL2TEST/AUTO/shellaa64.efi`, `XPSRAM/slbounce.efi` and `tcblaunch.exe` on the media. External components are excluded from this repository. |
| Device tree inputs | A stock XPS 13 9345 base DTB and the matching X1 EL2 overlay source, supplied as separate files. The builder checks both, removes exactly the ADSP and CDSP IOMMU overrides and checks the resulting tree. An earlier uncorrected tree coincided with SMMU faults and lockups. |
| Firmware backup | A private copy of the owner's device firmware under `omarchy-setup/firmware/windows-driverstore/`. Include an independent backup off the USB. |
| Account and disk plan | Use your own Omarchy configurator to prepare `user_configuration.json` and `user_credentials.json` at the media root. They can contain plaintext secrets. Never use another person's files. |

Use the full-disk LUKS/Btrfs profile with one user, German de-latin1 keyboard map, an EFI fallback, the linux-omarchy kernel, no custom commands and no deferred provisioning. The input configuration uses Limine. The Dell post-install step creates its own fallback loader. Both disk password fields must agree. Review the entire configuration, including account privileges and first-login automation, before booting. The builder checks for answer files without copying them into the EFI image. The live console validates the selected plan.

## 3. Bind to the right devices

Use a trusted environment that can inspect the internal disk read-only. The ordinary guarded Try desktop may hide NVMe entirely. These commands only list storage information. Keep the results private.

~~~sh
lsblk -o NAME,TRAN,MODEL,SIZE,LOG-SEC,PTUUID,PARTUUID,FSTYPE,LABEL,UUID,MOUNTPOINTS
lsblk -b -o NAME,START,SIZE /dev/nvme0n1
~~~

The supported device has 2,000,398,934,016 bytes and 512-byte logical sectors. Check the original partition map before building.

| Partition | Start in sectors | Length in sectors |
|---|---:|---:|
| 1 | 2048 | 204800 |
| 2 | 206848 | 32768 |
| 3 | 239616 | 3904813056 |
| 4 | 3905052672 | 1974272 |

Copy [profile.example.json](../profile.example.json) to a private directory outside the project. Its placeholders intentionally fail validation. Set the three values yourself.

- **usb_uuid** is the uppercase FAT filesystem UUID in XXXX-XXXX format.
- **usb_label** is the existing uppercase FAT label, at most 11 characters, using letters, digits, underscores or hyphens. CIDATA is rejected to avoid unattended setup.
- **disk_guid** is the lowercase PTUUID of the whole Windows GPT disk. A partition PARTUUID or filesystem UUID will fail the check.

The profile takes no passwords, network names or user details.

## 4. Build and verify

Adjust the paths below. The destination must be new and outside the source and media directories. It contains machine-specific data and stays private.

~~~sh
private="$HOME/xps-private"
python3 -B build.py \
  --media /mnt/omarchy \
  --profile "$private/profile.json" \
  --base-dtb "$private/dell.dtb" \
  --overlay "$private/x1-el2.dtso" \
  --output "$private/build"
(cd "$private/build" && sha256sum -c SHA256SUMS)
~~~

If needed, supply explicit paths with --ukify and --stub. The build rechecks the kernel, initramfs, command line and device tree inside the ARM64 EFI file. A digest mismatch calls for reviewing the source release, tools and device tree.

## 5. Integrate with a spare copy of the USB

Back up the bootable media and its GRUB configuration. On the spare copy, review and copy the generated XPSRAM/SETUP.EFI, XPSRAM/DELL.TAG, XPSINST.NSH and XPSSAFE.NSH at their relative paths. Compare any existing files before replacing them. The generated SHA256SUMS belongs with the private build. From the USB root run `sha256sum -c "$HOME/xps-private/build/SHA256SUMS"` to verify the four files.

Merge the two entries from [usb.grub.cfg](../src/usb.grub.cfg) into the existing GRUB menu before any last configuration overrides. Check that the normal live entry remains the default, with no automatic timeout, and run grub-script-check on the merged file. Keep the working loader and original recovery media. Test the live boot and cancel out of the installer before considering a real installation. See [the walkthrough](INSTALL.md).
