# Omarchy on the Dell XPS 13 9345

**Experimental ARM64 installer source · 64 GB Snapdragon X Elite · full-disk installation**

This project adds a keyboard-driven installer and read-only recovery option to a prepared Omarchy ARM64 USB. It builds the Dell boot files needed to start Linux from the encrypted internal SSD. A private build installed and booted on one physical laptop. This generalized source snapshot still needs a clean build and an end-to-end hardware test.

> **The final erase choice permanently removes Windows, its recovery partition and all other data on the internal SSD.** Keep an independent backup and recovery media. There is no dual-boot path.

## Start here

| Goal | Where to go |
|---|---|
| Inspect or test the source without accessing disks | Run `python3 -B test.py` on Linux. See [requirements](docs/BUILD.md). |
| Build for a matching laptop | [Private inputs, compatibility checks and build](docs/BUILD.md) |
| Use the prepared USB | [Installer walkthrough and recovery](docs/INSTALL.md) |
| Verify the first installed boot | [Hardware and boot checklist](POSTINSTALL.md) |
| Try battery reporting and internal audio on an installed system | [Optional ADSP handoff and private staging](adsp/README.md) |
| Build the NPU and dedicated disk unlock candidates | [Hardware support and verification](docs/HARDWARE.md) |
| Fix half-speed memory on Snapdragon X | [One device tree node](memory/README.md) |
| Keep the laptop cool under load | [CPU limits and early fans](cooling/README.md) |
| Run Qwen4 locally | [What is fastest on CPU, GPU and NPU](docs/LOCAL-AI.md) |
| Protect the installed Dell profiles during updates | [Pinned kernel and recovery](profiles/README.md) |
| Prepare a public repository | [Review, privacy and release checklist](docs/RELEASE.md) |

## Compatibility

The current profile requires Dell XPS 13 9345, kernel `7.3.6-47-omarchy`, EFI, EL2, approximately 62 GiB visible, one Samsung SSD 990 EVO Plus 2TB, and the original four-partition Windows layout specified in [the checks](src/check.py). The installer uses a German keyboard layout. The time zone comes from the owner's Omarchy configuration. Builds bind to a specific USB volume and GPT disk using a private profile. No real identifiers are supplied here.

Other SSDs, partition layouts, keyboard layouts, kernel releases and XPS variants need a reviewed port. Stop on a mismatch. Do not remove the checks to get past one.

## Reference laptop results, 21 and 22 December 2026

The private build used Dell firmware 2.14.0, Omarchy 4.6.1 and kernel `7.3.6-47-omarchy`. Keep the recovery USB available. Avoid suspend and kernel upgrades until you have a tested recovery path.

| Area | Observed on the reference laptop |
|---|---|
| Live Linux | 12 CPUs, EL2, 62.01 GiB visible, 40 GiB memory readback passed |
| Display and input | Internal 2560 × 1600 panel, Adreno X1-85 rendering, keyboard, touchpad and touch worked |
| Connectivity | Wi-Fi, DNS and HTTPS worked after installation. USB storage mounted on one port. |
| Storage | The built-in keyboard unlocked the visible disk prompt. The system mounted Btrfs on LUKS from the internal SSD and FAT at /boot. |
| Installed desktop | All 12 CPUs came up at EL2 with 62 GiB visible. Hyprland used the Adreno X1-85 and the internal 2560 × 1600 panel. |
| Audio and battery | Automatic ADSP 00826 attachment across boots. Numeric charge, four speaker amplifiers and PipeWire playback and microphone routes. Owner confirmed working audio and battery. |
| Fingerprint reader | Owner confirmed operation. |
| Local inference | GenieX v0.13.0 on CPU and Vulkan. Hexagon v73 passed a three-turn conversation with Qwen2.5 0.5B on a fresh hardware boot. Reconnecting crashed the compute DSP on two earlier boots. |
| Local Qwen4 | [Qwen4 35B A3B](docs/HARDWARE.md#qwen4-and-opencode) answered on CPU and on CPU with Adreno. OpenCode streamed a local CPU response. Short CPU + GPU + NPU requests worked. A sustained OpenCode request triggered a CPU thermal shutdown. [See the safety notes](docs/HARDWARE.md#thermal-shutdown). |
| Additional devices | Bluetooth LE discovery and backlight control passed. OV02C10 camera configuration succeeded. H.264 playback used software decoding. |
| Fastest local Qwen4 | [ToRc with the IQ3 model](docs/LOCAL-AI.md): about 30 tokens/s writing code. The NPU reads long prompts at 161–187 tokens/s, about twice the CPU. The GPU did not help. |
| Memory speed | [One missing device tree node](memory/README.md) doubled multi-thread reads, from about 50 to 105–118 GB/s. Now the default on the reference laptop. Warm restarts untested. |
| Cooling | [CPU limits, controller temperature reports and early fans](cooling/README.md) start automatically. Seven minutes of combined CPU and GPU load peaked at 72.4 °C. Fans work. No fan speed reading. |
| Boot and updates | Daily profile booted from the internal SSD. Integrity and update preflight passed. Matching module restoration was rehearsed offline. Rescue boot and a full upgrade remain unverified. |
| Shutdown | The live system sometimes left keyboard lights on after shutdown. |
| Suspend | Resume coincided with a kernel CPU stall warning and several service watchdog timeouts. Services recovered. The cause remains under investigation. |
| Untested | Camera capture, Bluetooth pairing, external displays, installed shutdown, physical recovery and kernel rollback |

An earlier ARM virtual machine rehearsal reached an encrypted login and tested recovery with virtual devices. The public builder was separately tested with a synthetic target profile, matching boot components and placeholder private files. These tests do not establish that a fresh build of this source will boot on another laptop.

## How it fits together

1. [The builder](build.py) checks the selected release and constructs a private setup image. It writes only to a new output directory. You supply the Omarchy media, hardware files and account configuration separately.
2. The [USB menu](src/usb.grub.cfg) starts the Dell setup image. [Early init](src/xps-init) mounts the live environment with a RAM overlay and masks the unattended path for this entry.
3. [The console](src/start) sets the SSD read-only, checks the disk and installation plan, verifies media and the local package keyring, and rehearses the boot image build. The [password check](src/check.py) requires two visible entries matching the saved disk password. The final choice defaults to keeping Windows.
4. Only explicit erase approval and a second hardware check allow the Omarchy ISO installer to run. [The final checks](src/finish) test the LUKS passphrase, root and EFI mounts, install the Dell boot files and keep a previous image for recovery.

The shareable variant omits the private first-login automation and personal setup notes. It installs a neutral checklist under `/usr/local/lib/xps9345/POSTINSTALL.md`. Any other automation comes from the media you supply.

## License

This project is licensed under the [GNU General Public License, version 2 only](COPYING.GPL-2) (SPDX `GPL-2.0-only`). The early init script adapts mkinitcpio startup code and retains its original license notice. External boot components, firmware and installation media are supplied separately and remain subject to their own licenses.
