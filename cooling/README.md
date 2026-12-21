# Dell XPS 13 9345 cooling experiment

The daily profile on this 64 GB X1E machine booted with 30 critical-only CPU zones. The CPU frequency cooling devices had no bindings to those zones. A sustained request had already triggered a 115 °C hardware protection shutdown. Two independent changes now run on the test machine. This repository's generic installer does not install either automatically.

## CPU protection

[limit.py](limit.py) samples 30 CPU, eight GPU and four NPU sensors four times per second. It limits the three SCMI CPU frequency policies using the highest reading. The service can write only those three CPUFreq maximums in sysfs. It does not change thermal trip points, firmware settings, the power profile, GPU or NPU clocks. The caps apply to the entire desktop on the daily profile.

| Enter at | Cap per cluster | Release at or below |
|---|---:|---:|
| Cool | 2.5152 GHz | — |
| 60 °C | 2.1888 GHz | 54 °C |
| 66 °C | 1.6704 GHz | 60 °C |
| 71 °C | 1.1904 GHz | 64 °C |
| 76 °C or invalid sensor | 0.7104 GHz | 67 °C |

Each release requires 20 consecutive cool samples and drops one restriction at a time. A new lower external cap takes precedence. The controller checks the result after allowing the kernel's asynchronous policy update to complete. It requests the lowest limit on a monitoring failure. Its watchdog cannot protect against a kernel hang or power loss. Keep firmware and kernel thermal protection enabled.

Run `python3 -I cooling/test-limit.py` for fixture tests. On the machine, all five settings were verified on all three policies at idle, including clock readback and restoration. Under an eight-worker Qwen4 test the first throttle tier engaged. The independent model test watchdog stops the isolated CPU workload at 66 °C, before the higher tiers.

## Embedded controller

The thermal protocol comes from Aleksandrs Vinarskis' [v9 series](https://lore.kernel.org/all/20261207-dell-xps-9345-ec-v9-0-682283292169@vinarskis.com/), in particular the [driver](https://lore.kernel.org/all/20261207-dell-xps-9345-ec-v9-2-682283292169@vinarskis.com/) and [device tree](https://lore.kernel.org/all/20261207-dell-xps-9345-ec-v9-3-682283292169@vinarskis.com/). This local backport includes temperature reporting only. It has no IRQ handler, suspend command, fan speed override or flash operation. The existing tree exposes the necessary ADC channels. The embedded overlay enables the otherwise idle 100 kHz I²C controller at b94000 and adds one client at address 0x3b.

On the exact original kernel, `bash cooling/build` uses its matching build tree. Review the overlay offline against the actual booted tree first. Verify the bus, pin ownership, matching source version and all seven ADC channels. Never load a generic module on another board. No private device tree or prebuilt module is distributed here.

The first stage leaves reports off. [feed.py](feed.py) compares the driver's readings against direct IIO readings in EC order (330, 331, 324, 325, 326, 327, 328). It then enables the profile and checks for complete transfers. Each report contains seven temperatures. A successful transfer confirms I²C delivery only. The driver cannot read fan RPM. Neither long-term stability nor suspend/resume has been established.

The matching local services are conditional on `xps.daily=1`. The EC service also requires the pinned 7.3.6-47-omarchy kernel. There are no EFI, initramfs or recovery changes. The first automatic start after reboot still needs verification. Check `systemctl status xps-thermal xps-ec-feed` and the `reports` and `errors` counters in `/sys/module/xps_ec_feed/parameters/`. Reports should increase and errors should stay at zero.

For rollback, stop inference first. Disable and stop `xps-ec-feed.service` to stop reporting. Leave the overlay in place until the next regular reboot. The kernel warns that removing the status property live can leak memory. The independent CPU limiter still works without the EC module. To retire the limiter too, disable and stop `xps-thermal.service` after the system cools. It restores the original ceilings on a clean cool stop. Avoid sustained compute without verified replacement cooling.
