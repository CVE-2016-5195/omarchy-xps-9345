# Dell XPS 13 9345 cooling experiment

The daily profile on this 64 GB X1E machine booted with 30 critical-only CPU zones. The CPU frequency cooling devices had no bindings to those zones. A sustained request had already triggered a 115 °C hardware protection shutdown. Two independent changes now run on the test machine. This repository's generic installer does not install either automatically.

## CPU protection

[limit.py](limit.py) samples 30 CPU, eight GPU and four NPU sensors four times per second. It limits the three SCMI CPU frequency policies using the highest reading. The service can write only those three CPUFreq maximums in sysfs. It does not change thermal trip points, firmware settings, the power profile, GPU or NPU clocks. The caps apply to the entire desktop on the daily profile.

| Enter at | Cap per cluster | Release at or below |
|---|---:|---:|
| Cool | 2.5152 GHz | — |
| 67 °C | 2.1888 GHz | 63 °C |
| 69.5 °C | 1.9200 GHz | 66.5 °C |
| 71.2 °C | 1.6704 GHz | 67.5 °C |
| 73 °C | 1.1904 GHz | 68 °C |
| 76 °C or invalid sensor | 0.7104 GHz | 69 °C |

These steps date from 22 December 2026 and assume the [early fan response](#early-fans) below. The first version started at 60 °C.

Each release requires 20 consecutive cool samples and drops one restriction at a time. A new lower external cap takes precedence. The controller checks the result after allowing the kernel's asynchronous policy update to complete. It requests the lowest limit on a monitoring failure. Its watchdog cannot protect against a kernel hang or power loss. Keep firmware and kernel thermal protection enabled.

Run `python3 -I cooling/test-limit.py` for fixture tests. The first version was verified on all three policies at idle, including clock readback and restoration. The current steps were exercised by the soak test below. The separate model watchdog now stops the isolated workload at 75 °C.

## Embedded controller

The thermal protocol comes from Aleksandrs Vinarskis' [v9 series](https://lore.kernel.org/all/20261207-dell-xps-9345-ec-v9-0-682283292169@vinarskis.com/), in particular the [driver](https://lore.kernel.org/all/20261207-dell-xps-9345-ec-v9-2-682283292169@vinarskis.com/) and [device tree](https://lore.kernel.org/all/20261207-dell-xps-9345-ec-v9-3-682283292169@vinarskis.com/). This local backport includes temperature reporting only. It has no IRQ handler, suspend command, fan speed override or flash operation. The existing tree exposes the necessary ADC channels. The embedded overlay enables the otherwise idle 100 kHz I²C controller at b94000 and adds one client at address 0x3b.

On the exact original kernel, `bash cooling/build` uses its matching build tree. Review the overlay offline against the actual booted tree first. Verify the bus, pin ownership, matching source version and all seven ADC channels. Never load a generic module on another board. No private device tree or prebuilt module is distributed here.

The first stage leaves reports off. [feed.py](feed.py) compares the driver's readings against direct IIO readings in EC order (330, 331, 324, 325, 326, 327, 328). It then enables the profile and checks for complete transfers. Each report contains seven temperatures. A successful transfer confirms I²C delivery only. The driver cannot read fan RPM. Neither long-term stability nor suspend/resume has been established.

The matching local services are conditional on `xps.daily=1`. The EC service also requires the pinned 7.3.6-47-omarchy kernel. There are no EFI, initramfs or recovery changes. All three services started automatically on later boots. Check `systemctl status xps-thermal xps-ec-feed` and the `reports` and `errors` counters in `/sys/module/xps_ec_feed/parameters/`. Reports should increase and errors should stay at zero.

## Early fans

**The fans work, but left alone they respond late.** The controller chooses fan speed from the board temperatures it is sent, and the board warms much more slowly than the CPU. In a test, reporting the third sensor (`sys_therm3` in the v9 series) as 60 to 70 °C made the fans audible while the board was near 38 °C.

[boost.py](boost.py) uses this. When any CPU sensor reaches 55 °C it reports that one sensor as 70 °C, and it returns to real values once the CPU is below 50 °C. It never reports less than the real value. Stopping, killing or freezing the service, and stopping the feed, all returned the controller to real readings in tests. The service needs the EC module above and `/dev/i2c-*`. The owner found the fans very quiet even under load.

A 200-second Qwen4 soak on the CPU, in tokens per second:

| Setup | Long-prompt reading | Code | Prose | Peak |
|---|---:|---:|---:|---:|
| First limits, no early fans | 63.8 | 26.1 | 17.8 | 72.0 °C |
| First limits, early fans | 78.2 | 30.4 | 21.6 | 71.2 °C |
| Current limits, early fans | 79.1 | 32.3 | 23.8 | 71.6 °C |

One run each. **No fan speed reading is available.** The controller read that Dell's ACPI tables use returned the same bytes with the fans audibly running, so it was not turned into a sensor. No attempt was made to guess other controller commands.

## Rollback

Stop inference first. Disable and stop `xps-fan-boost.service` first if it is installed. Disable and stop `xps-ec-feed.service` to stop reporting. Leave the overlay in place until the next regular reboot. The kernel warns that removing the status property live can leak memory. The independent CPU limiter still works without the EC module. To retire the limiter too, disable and stop `xps-thermal.service` after the system cools. It restores the original ceilings on a clean cool stop. Avoid sustained compute without verified replacement cooling.
