# Memory speed on the XPS 13 9345

**Stock `7.3.6-47-omarchy` reads memory at about half speed on this laptop.** The memlat driver is built into the kernel, but the device tree lacks the node that starts it. This is tracked in [omacom/omarchy issue 18254](https://github.com/omacom/omarchy/issues/18254), where the fix was found. One node is enough: see [memlat.dtso](memlat.dtso).

| Reading threads | Before | With the node |
|---|---:|---:|
| 1 | 48–51 GB/s | 61 GB/s |
| 4 | 48–51 GB/s | 97–99 GB/s |
| 6 | 48–51 GB/s | 105–118 GB/s |

Each value is a range over several boots. With the node active, `/sys/class/devfreq` also lists `ddr`, `llcc` and `ddr-qos`.

## Applying it

There is no installer for this step. The reference laptop uses a copy of its working boot image in which only the `.dtb` section changed:

~~~sh
dtc -@ -I dts -O dtb -o memlat.dtbo memlat.dtso
fdtoverlay -i base.dtb -o new.dtb memlat.dtbo
~~~

The compiler prints address-cell warnings for this small overlay. They are expected.

Use the `.dtb` from the image that already boots on your machine as `base.dtb`. Compare both trees as text and confirm that the node is the only difference. Install the new image under its own name with its own boot menu entry. **Keep the old entry**, and make the new one the default only after it has worked for you.

## Stability

- On this laptop, seven minutes of combined 10-thread CPU and GPU load passed with no reset or new kernel error, at a peak of 72.4 °C. It has been the default since 22 December 2026.
- In the issue, a Yoga Slim 7x owner reported a reset under GPU load, and a black screen after a warm restart into a kernel without the node. Another owner reported a six-hour load test on this kernel without a problem.
- Shut down fully before switching between entries with and without the node. Warm restarts have not been tested on this laptop.
- No gain in Qwen4 speed was demonstrated from this change alone. Power use was not measured.
