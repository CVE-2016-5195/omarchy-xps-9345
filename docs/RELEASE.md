# Before publishing

**Current status.** Development snapshot. A separate private USB contains the owner's live configuration. This directory contains a generalized derivative. Do not initialize a repository at the USB root.

## Validate on hardware

- [x] Record the laptop model, SSD model, memory size, kernel version and firmware version. Omit serials, volume IDs, user names and network names.
- [ ] Test a private build from a clean checkout and independently acquired inputs. Confirm the default live entry, both recovery paths, cancellation and incorrect target rejection.
- [ ] Confirm the physical installation, first unlock with the built-in keyboard, independent internal boot and encrypted root. Verify the fallback and rollback with matching modules.
- [ ] Complete [POSTINSTALL.md](../POSTINSTALL.md). Record failures and unknowns alongside successes. Test power-off and recovery from an update before declaring support.
- [ ] Document exact source revisions and permitted acquisition paths for the kernel, firmware, Omarchy ARM64 release, EFI dependencies and device tree. Record the tool versions used. Avoid uploading any personal media or binaries.

## Review the repository

Copy **only this directory** to a clean working directory. Work from that copy. The allowlist in .gitignore is a convenience. Inspect the staged files, including hidden files and any history, before sharing. The included SHA256SUMS describes the exported text snapshot. Regenerate it after reviewed edits.

~~~sh
sha256sum -c SHA256SUMS
python3 -B test.py
git init
git add --dry-run .
~~~

Once you have reviewed the list, stage only named files you intend to publish and review the complete staged diff. Never use force-add on a private input. Verify that only intended source files, tests, documentation and source checksums are staged.

Exclude answer files, personal layers, passwords and hashes derived from them, Wi-Fi settings, private profiles, local paths, GPT or FAT identifiers, logs, screenshots, dumps, firmware, device trees, EFI images, ISO files and generated artifacts. Replace any secret exposed in prior history before creating a public repository.

## Source and licensing notes

- The early init script retains its GPL-2.0-only header from the mkinitcpio-derived startup code. A copy of the GPL version 2 text is in [COPYING.GPL-2](../COPYING.GPL-2). This snapshot adapts the startup path for an Omarchy USB with a RAM overlay and a guarded console.
- The project calls separately supplied Omarchy, systemd, GRUB, cryptsetup, mkinitcpio, firmware and boot components. None of their binary payloads are included. Review their provenance and terms before distributing any built images.
- The project is licensed under GPL-2.0-only. Preserve the license text and upstream notices. Review attribution and redistribution terms before adding third-party code or data.
- Keep the limitation to the tested hardware and software combination visible in any release. Update the README when physical tests change the evidence.
