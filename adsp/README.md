# Experimental XPS 13 9345 battery and audio handoff

The reference 64 GB XPS runs Linux at EL2. The base installer blocks the Qualcomm DSP driver. This optional **installed-system** experiment starts the audio DSP (ADSP) from EFI and lets Linux attach to it. The compute DSP stays offline. The installer, normal boot, previous kernel and USB recovery paths stay unchanged.

**The reference machine now attaches automatically across fresh boots.** The [follow-up hardware work](../docs/HARDWARE.md) covers the protected audio and compute profiles. The standalone procedure below remains an opt-in trial. The helper and modified PAS driver are unsigned, kernel-specific modules. A failed trial can hang during startup. Keep a working normal entry, a backup of the ESP and matching modules, and recovery media. Do not publish staged files. They include third-party firmware and your private boot configuration.

## What worked

With Dell firmware 2.14.0, ADSP build 00826 and Linux 7.3.6-47-omarchy, the DSP had announced a restart before the Linux SMP2P signalling driver handled it. Both endpoints supported restart acknowledgement. The DSP flag was set, Linux's acknowledgement was clear and both ready and handover were low. An earlier 00810 trial also failed to attach. This does not establish that the firmware version caused the failure.

Asking the existing SMP2P interrupt thread to scan the pending announcement once caused Linux to acknowledge it. The DSP then raised ready and handover. Reprobing the offline ADSP device brought up ten RPMsg devices, the PMIC battery service and the Dell sound card. Linux and UPower reported changing battery data. Four SoundWire amplifiers attached, PipeWire exposed speakers and internal microphones, and a quiet playback stream reached the four-channel PCM at 48 kHz. The owner confirmed working audio and battery reporting. Microphone capture, charger transitions and suspend/resume still need separate confirmation. The amplifier driver warned about VPHX supply configuration and retained its defaults. Keep the volume moderate.

The [helper](xps_adsp_handoff.c) checks the board, test device tree, bound driver and message format. It requests one scan only for the observed pending restart and waits up to 150 short sleeps for genuine ready and handover flags. On failure the [late hook](xpsadsp) skips attachment and lets boot continue. It never writes shared status flags or resets the DSP. The [early hook](xpsqrtr) loads QRTR before udev. PMIC GLINK must bind before PAS attaches. The optional build leaves out the private diagnostic tracer.

Compare [Linux 7.3.6 SMP2P](https://github.com/gregkh/linux/blob/v7.3.6/drivers/soc/qcom/smp2p.c) with the [EL2 branch's probe-time scan](https://github.com/jglathe/linux_ms_dev_kit/blob/1be5a8de07193193f9df17aab35d46c82f842f15/drivers/soc/qcom/smp2p.c). The test keeps the distribution's SMP2P driver. It uses [qebspil](https://github.com/stephan-gh/qebspil/releases/tag/v1) before [slbounce](https://github.com/TravMurav/slbounce) and adds only `qcom,broken-reset` to the ADSP node of the project's EL2 tree. Do not add DSP IOMMU overrides.

## Build privately

Run `python3 -B adsp/test.py` from the repository root with Python 3.11+, GCC, a POSIX shell and zstd. The tests simulate the kernel handshake and hook ordering and exercise the archive builder without touching devices.

Staging requires the matching installed ARM64 system, kernel headers and modules, GNU make, GCC, modinfo, zstd, ukify, the systemd ARM64 stub and the kernel build tree's dtc and fdtoverlay. Use a private workspace outside this repository and the ESP. Supply these files yourself from trusted sources.

| Input directory | Files |
|---|---|
| `inputs/` | A copy of the known-good normal `XPSBOOT/boot.efi` from this installation, upstream v1 `qebspilaa64.efi`, and the matching Dell `qcadsp8380.mbn` and `adsp_dtbs.elf` pair from one 00826 Windows driver package |
| `remoteproc/` | [Linux stable v7.3.6 drivers/remoteproc](https://github.com/gregkh/linux/tree/v7.3.6/drivers/remoteproc) files `qcom_q6v5_pas.c`, `qcom_common.h`, `qcom_pil_info.h`, `qcom_q6v5.h` and `remoteproc_internal.h` |

The [builder](stage.py) checks SHA-256 pins, sets early attachment on the X1E ADSP descriptor and disables CDSP auto-boot in a temporary copy. It preserves the normal image's kernel and unlock hook, keeps the PAS autoload block, permits explicit PAS insertion and keeps FastRPC blocked. Use a new output directory. Review the build as an unprivileged user.

~~~sh
python3 -B adsp/stage.py "$PRIVATE/inputs" "$PRIVATE/remoteproc" "$PRIVATE/test-esp"
~~~

The five generated files form a private overlay for the internal ESP. Review them before deployment. The builder never installs them. On the reference installation the EFI shell, slbounce, tcblaunch and volume marker were already present. Check for name conflicts, especially any shared EFI firmware paths. Back up existing files before copying the five files to matching paths. Leave `XPSMAIN.NSH`, `XPSPREV.NSH` and their images untouched.

## Try it without replacing the boot menu

At the installed GRUB menu, highlight the first entry, press **E**, change only `XPSMAIN.NSH` to `XPSBATT.NSH` in the chainloader line, then press **Ctrl+X**. This menu edit lasts for one boot. Leave the normal entry as default until a full test succeeds. After unlocking and logging in, check locally with the following commands.

~~~sh
journalctl -k -b -g 'XPS handoff|attaching to adsp|adsp is now attached'
grep . /sys/class/remoteproc/remoteproc*/{name,state}
cat /sys/class/power_supply/qcom-battmgr-bat/{capacity,status}
upower -i /org/freedesktop/UPower/devices/DisplayDevice
aplay -l
arecord -l
wpctl status
~~~

Look for ADSP `attached`, a numeric capacity, charging changes when power is connected and disconnected, and real playback and capture devices. Verify audible playback quietly. Detection alone does not confirm microphone quality. If the test fails, boot the unchanged normal entry. Restore any saved files and remove only the files added for this trial. The regular kernel refresh hook does not rebuild this optional image. Retire it or rebuild and revalidate it before changing kernels.
