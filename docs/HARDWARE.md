# Dell XPS 13 9345 hardware notes

These findings come from a single 64 GB X Elite laptop at EL2 with Dell BIOS 2.14.0, Omarchy 4.6.1 and kernel `7.3.6-47-omarchy`. They concern optional installed-system profiles. The USB installer still starts conservatively. All firmware, third-party binaries, compiled modules, keys, model weights, hardware identifiers and local logs stay outside this repository.

## What worked on 21 December 2026

- The internal keyboard unlocked LUKS. The [unlock hook](../unlock/unlock) moves the prompt to tty2 while routine boot output stays on tty1. Only cryptsetup reads the secret. The [calling branch](../unlock/branch) restores the kernel console level and retries on the main console if the other VT fails. It expects the German keymap from this installer.
- The [ADSP handoff](../adsp/README.md) worked automatically on fresh boots. The battery reported numeric capacity and charge state, four SoundWire amplifiers attached, playback reached a four-channel 48 kHz PCM and PipeWire exposed microphones. The owner confirmed audio, battery and fingerprint operation. No biometric data was collected.
- Bluetooth LE discovery, Wi-Fi, touch input, the internal panel and brightness controls worked. Vulkan filter output matched 45 CPU reference frames. H.264 playback used software. Camera configuration succeeded without capturing any images. External displays, recording, pairing and all port combinations still need testing.
- The kernel's short device suspend test passed. Actual sleep had previously produced a CPU stall, watchdog delays and PCIe errors. Reliable sleep, shutdown, wake alarms and hardware video decode remain open.

## Building private candidates

This is a manual developer workflow. Keep the known-good menu, stock kernel, matching modules and recovery USB available. Never load a mismatched firmware pair or try to restart a preloaded DSP. A hang can require a power cycle. Do the builds on the pinned ARM64 system outside the checkout, as an unprivileged user.

1. Prepare the five exact kernel source files and audio inputs in [the ADSP instructions](../adsp/README.md). The input `boot.efi` must be the original pre-DSP Dell UKI. Its controller, keymap, encrypted-root arguments and installed disk must match. The builder checks the original encrypt hook and replaces only the prompt block. It verifies the complete resulting hook.
2. Obtain Dell's [A21 chipset package](https://downloads.dell.com/FOLDER15220085M/1/Qualcomm-Chipset-Driver_D0JXT_WINARM64_2.1.0.72_A21.EXE) for this model and verify its catalog checksum. Extract the matched `qccdsp8380.mbn` and `cdsp_dtbs.elf` pair from CDSP 00091. Keep ADSP 00826. Provide the vendor shell separately for user-space compute. The [00094 evaluation firmware](https://kernel.googlesource.com/pub/scm/linux/kernel/git/firmware/linux-firmware/+/db9b63a5baeddf32fa1635507383adeae997fbc3) documents a related sleep fix, but its test certificate differs from Dell's production chain. It was never installed here.
3. Build the compute-only variant of [qebspil](https://github.com/stephan-gh/qebspil/tree/8e4d9e676a3b3afe136cda9b953a2139ff1a32d0) with its pinned submodules. Use an isolated copy named `source` alongside copies of [adapt.py](../cdsp/adapt.py) and [guard.h](../cdsp/guard.h). First apply the [Book4 Edge notification patch](https://github.com/n1c0la84/book4-edge-linux/blob/main/install/el2/qebspil-aoss-load-state.patch) with SHA-256 `978c8944dd66a4897c1060f2723e96ec694a7c7b5a0194498021136e6bd48fba`. Then run `python3 -I adapt.py` from its parent and build the ARM64 EFI driver with the project's Makefile. Supply the output as `qmpcdsp.efi`. The stage requires the exact local build digest. Review differences on another toolchain. The existing ADSP-only preloader remains separate.
4. Put the additional inputs beside the private audio inputs. From the repository root, run the following commands with your own paths.

```sh
python3 -I cdsp/test-cdsp.py
python3 -I unlock/test-ui.py
python3 -I cdsp/stage.py "$INPUTS" "$REMOTEPROC" "$PRIVATE/candidates"
```

The [candidate builder](../cdsp/stage.py) first runs the pinned audio build. It adds one CDSP device tree property and checks the resulting tree digest. A [second handoff helper](../cdsp/xps_cdsp_handoff.c) watches the compute processor's readiness. The [PAS change](../cdsp/attach.patch) requests attach only after the handoff succeeds and disables recovery on this attach-only processor. The audio-only module remains available if the combined module will not load. FastRPC autoload stays blocked. No user login diagnostic, workload, account or access rule is installed by the public build.

The output includes names that already exist on an installed system. **Do not copy the whole directory onto the ESP.** Review the new scripts against the current ones. Add the separate hardware candidate, its preloader and matched dependencies under their own names. Keep the original loader and normal image available. Test by substituting `XPSHW.NSH` only in a one-boot GRUB menu edit after verifying the referenced files. For the audio-only path the original ADSP candidate remains in `XPSBATT.NSH`. Promote a profile only after booting and checking it. [Daily and recovery instructions](../profiles/README.md) describe the later stage.

## GenieX and shared memory

The test used [GenieX v0.13.0](https://github.com/qualcomm/GenieX/releases/tag/v0.13.0), [llama.cpp 56354d9](https://github.com/ggml-org/llama.cpp/tree/56354d960f6da37d0de1d52f3cc5254b24298423) and Qwen2.5 0.5B Instruct Q4_0. The regular CPU path works. The local GPU build uses a matching Vulkan backend and a private [device alias patch](../geniex/geniex-vulkan.patch) because the stock GPU alias requests OpenCL. The actual device log selected Vulkan0 on the Adreno X1-85 and offloaded all 25 layers. Small-model CPU decode was faster in the measured runs. No stock library was replaced.

On the compute path, isolate the unused ADSP RPC endpoint before loading stock FastRPC. Limit access to the nonsecure CDSP node and system DMA heap for the one session. Check the v73 firmware, current fault log and driver state. The private test used the corresponding unsigned CDSP shell, [FastRPC v1.0.10](https://github.com/qualcomm/fastrpc/tree/v1.0.10) with queue-monitor support, and Qualcomm's calculator sample. See [the upstream queue discussion](https://github.com/qualcomm/fastrpc/issues/377). Never remove a driver while an RPC remains pending.

Two transient shared-buffer tests reported wrong maxima despite correct sums. The [revised diagnostic](../geniex/persistent.c) queries capabilities in the open calculator session, uses three independent static mappings, brackets host access with DMA synchronization and checks inputs again on the CPU. To test its logic without DSP access, set `FASTRPC_INCLUDE` to the FastRPC headers directory and run `python3 -I geniex/verify.py`. The live sample requires the matching calculator stub, skeleton, FastRPC library and shell separately. No binary components are included.

One fresh boot passed three copied and nine mapped comparisons. An interactive GenieX process then answered an arithmetic question, explained solar panels in 59 tokens at 80 tokens/s and answered a geography question after two minutes idle. The log identified HTP0 Hexagon, 25 of 25 layers, 330.17 MiB model data, 12 MiB KV and 8.44 MiB compute. Both DSPs remained attached after cleanup. This result cannot separate the effects of timing, the loader and the allocation changes. It is not a general benchmark.

**Use one FastRPC binding per fresh boot.** Two earlier rebinds triggered `sleep_statsi.c:537` on 00091. One failure preceded any model or arithmetic. Stop on a wrong result, fault, timeout or fallback. Do not retry on a crashed processor. Revert to the audio-only entry for daily use if instability recurs.

## Qwen4 and OpenCode

> **Newer results:** [Qwen4 speed on CPU, GPU and NPU](LOCAL-AI.md), 22 December 2026. The sections below record the earlier tests.
>
> **Thermal shutdown on the reference laptop.** This happened before the [cooling services](../cooling/README.md) existed. Avoid sustained inference without them. Read the [incident and workload limits](#thermal-shutdown) before experimenting.

The larger model test used [Qualcomm's Qwen4 35B A3B recipe](https://aihub.qualcomm.com/models/qwen4_35b_a3b) and [Unsloth revision 3260a77](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/3260a77d6f04ad2a5b227b1915b6a1d148140fad/UD-Q4_K_M). Both UD-Q4_K_M shards passed the publisher's SHA-256 checks. Together they occupy 35,184,587,040 bytes. Keep them in the same model directory. These tests used text input on the 64 GB system.

GenieX v0.13.0 used memory mapping, disabled weight repacking and disabled thinking. The server used a 16,384-token context. CPU mode and the private Vulkan build each gave correct arithmetic answers. With four layers offloaded, the backend assigned layers 38 through 41 to Vulkan0 and retained the rest on CPU. The model process accumulated 583 ms of Adreno engine time during a second, warm request. A separate local API check produced the expected structured tool call with the correct city argument. It did not execute a tool.

On the same short explanatory prompt, CPU generated 79 tokens in 7.85 seconds. CPU with Vulkan generated 58 tokens in 9.24 seconds. These are single warm requests including prompt processing. Output lengths differ. The measurements do not establish which split is fastest for a coding session.

[OpenCode's custom provider](https://opencode.ai/docs/providers) worked with version 2.5.1, the OpenAI-compatible provider package and a fixed local model ID. An authenticated loopback endpoint forwarded only chat requests for that model into a private GenieX network namespace. The endpoint kept the model and device configuration fixed across requests. OpenCode's first streamed Build request on CPU took about 193 seconds, including its initial context. Budget for prompt processing when setting client timeouts.

### First combined run on the daily profile

The internal daily profile booted with both DSPs attached. Battery capacity, speaker and microphone routes were present. FastRPC was absent until requested. The integrity check covered 27 boot files and 8,518 runtime files. The guarded update preflight passed after the test. The separate rescue profile still needs a physical boot.

**The first combined Qwen4 run stopped before it answered.** All twelve calculator comparisons passed. A private registry linked the matching CPU, Vulkan and Hexagon backends. Selecting HTP0 and the patched GPU alias, with four offloaded layers and 1,536 MiB advertised for HTP0, assigned layers 0–37 to CPU, 38 to HTP0 and 39–41 to Vulkan0. The backend allocated 656.74 MiB of Hexagon model buffers and 48.23 MiB of Vulkan model buffers. Allocation alone cannot establish successful inference.

The backend stopped at `dspqueue_read` with `0x0000002e`. FastRPC defines this as [AEE_EINTERRUPTED](https://github.com/qualcomm/fastrpc/blob/v1.0.10/inc/AEEStdErr.h). The cause of the interruption is unknown. Both DSPs remained attached, no kernel memory kill or DSP restart was observed, and the runner released FastRPC and restored heap permissions. Do not retry a cancelled queue or rebind the driver on this boot.

### Smaller batches and recurrent cache placement

On the second daily boot, all 12 arithmetic comparisons passed again. The server used 128 tokens per physical batch and kept the 256-expert matrices off Hexagon. Hexagon's model allocation fell from 656.74 to 48.36 MiB. The process aborted after it placed the recurrent cache and before any queue submission appeared in the trace. Both DSPs remained attached and the runner released the temporary driver. There was no core dump, so the exact failing instruction on hardware is unknown.

A separate offline test reproduced the abort using the same model, GenieX and Adreno, with host memory reserved for a simulated device. The initial operation filter rejected `FILL` on layer 38's recurrent cache. Allowing that operation alone exposed a second rejection for `CPY`. The [llama.cpp scheduler](https://github.com/ggml-org/llama.cpp/blob/56354d960f6da37d0de1d52f3cc5254b24298423/ggml/src/ggml-backend.cpp#L1352-L1373) aborts if an operation cannot run where its output is already allocated.

The revised `GGML_HEXAGON_OPFILTER` rejection pattern is `(?!(MUL_MAT|FILL|CPY|NONE|VIEW|RESHAPE|PERMUTE|TRANSPOSE)$).*`. With both cache operations available, scheduling succeeded. The server returned three correct answers, including a request spanning multiple batches. The CPU executed the simulated device's work. This test establishes graph placement only.

### Short combined requests

On a third fresh daily boot, all twelve arithmetic checks and both Qwen4 startup answers passed. The [private batch adapter](../geniex/small-batch.c) uses the GenieX v0.13.0 C SDK and supplies 128-token logical and physical batches for this specific model and device selection. It was loaded only in the isolated model process. It depends on that exact SDK layout.

With the revised cache filter, the second answer recorded 37 nonempty completed Hexagon batches and 660 ms of Adreno engine time. The trace identified dense matrix products on layer 38. CPU weights and the Vulkan layers were also active. The server produced a valid structured tool call without executing a tool.

On the explanatory prompt used above, mixed mode streamed 77 tokens in 15.22 seconds, including 1.45 seconds to the first token. The process used 171.11 CPU seconds across its threads and 1.73 seconds of Adreno engine time. This split averaged 5.06 tokens per second end to end. CPU alone was faster on that prompt. These are individual runs with different output lengths and response streaming settings.

### Thermal shutdown

**The subsequent OpenCode Build request did not complete.** The kernel repeatedly requested a hardware protection shutdown for high temperature on the CPU sensor named `cpu1-3-btm-thermal`. That sensor has a critical threshold of 115 °C. All 30 CPU thermal zones exposed a critical trip only. The system exposed CPU frequency cooling devices, but none was attached to those zones. This does not establish whether the fans or firmware controls were working. There was no recorded memory kill or DSP restart.

The mixed service was transient, with automatic restart disabled. After reboot, the server and FastRPC were absent. The desktop power profile, firmware and kernel thermal thresholds were unchanged.

The experimental [workload guard](../geniex/thermal.py) was added **after** this event. It protects only processes launched through the guarded Qwen4 path. It does not repair platform cooling or apply to unrelated workloads. The private launcher runs its preflight before opening FastRPC, checks temperatures again before loading the model and rejects new requests at 68 °C. The guard checks 30 CPU, eight GPU and four NPU sensors. It requires a working user systemd CPU controller, pins the worker to one CPU per cluster and checks its actual quota.

| Condition | Application behavior |
|---|---|
| A sensor is missing or invalid, or startup temperature is at least 60 °C | Refuse startup |
| Normal operation | Limit total worker CPU time to 1.8 cores |
| Any monitored sensor reaches 68 °C | Reduce to 0.6 cores until all readings fall to 58 °C or lower |
| Any monitored sensor reaches 78 °C or monitoring fails | Request 0.2 cores and initiate shutdown. The server supervisor receives EOF so in-flight DSP work can drain. |

The server guard expects a private supervisor that handles EOF gracefully. Do not wrap an arbitrary application and assume this behavior. An orderly shutdown can take time. Hardware thermal protection must stay enabled.

Run `python3 -I geniex/test-thermal.py` for sensor, quota and shutdown simulations. A separate idle user-scope test on the laptop verified the real quotas, affinity and response to synthetic overheating. **Sustained inference with these controls has not been validated.** No server starts automatically.

### Platform cooling and CPU retest

The [thermal-only EC backport and CPU protection](../cooling/README.md) were installed after the shutdown. The kernel had an ADC driver but no bound XPS EC client. The board sensors were readable. During initial validation, each driver's temperature agreed with a separate read of the corresponding IIO channel to within 0.03 °C. Both interfaces read the same physical sensors. The controller accepted thousands of complete seven-channel reports with zero recorded errors during the tests. No RPM measurement was available.

The CPU retest used the same two UD-Q4_K_M shards, mapped weights, no weight repacking, no thinking, and the same arithmetic and explanatory prompts. The test read GenieX's own generation timing separately from prompt processing. It pinned workers with the matching v0.13.0 SDK and ggml thread-pool settings. The protected test process ran in a network namespace without access to the GPU, FastRPC or the DMA heap. An independent watchdog stopped individual tests on power loss, a reporting or sensor failure, a timeout or 66 °C.

| GenieX CPU workers | Prose generation (tokens/s) | Highest observed chip temperature |
|---|---:|---:|
| Four on one cluster | 10.68 | 57.4 °C |
| Six across three clusters | 9.81 | 58.8 °C |
| Eight across two clusters | 9.60 | 62.8 °C |
| Four with weight repacking | 10.11 | 60.6 °C |

The four-worker server, with a 16,384-token context and separate warm requests, generated 79 prose tokens at 10.86 tokens/s and 128 code tokens at 10.32 tokens/s. Including prompt time, rates were 9.11 and 8.84 tokens/s. Peak temperature was 61.8 °C. The eight-worker test engaged the first system throttle tier. These are short, individual tests at conservative CPU limits. They do not measure an equilibrium temperature or establish sustained combined CPU, GPU and NPU performance.

[Qualcomm's GenieX v0.13.0 Q4_K_M results](https://github.com/qualcomm/ai-hub-models/blob/main/src/qai_hub_models/models/qwen4_35b_a3b/perf.yaml) report separate CPU, GPU and NPU configurations on a Snapdragon X Elite reference system. At context 512 the respective decode rates were 19.86, 10.79 and 9.01 tokens/s. At context 4,096 the NPU processed the prompt at 141.75 tokens/s and generated 8.65 tokens/s. A prompt rate is not a reply rate. There is no three-device measurement in that table. [GenieX's platform guide](https://github.com/qualcomm/GenieX/blob/main/docs/en/get-started/platforms.mdx) defines its llama.cpp hybrid setting as per-tensor scheduling on Hexagon and CPU. The earlier three-device XPS experiment used explicit device placement and a private Vulkan build. The different clocks, prompts, device selections and operating environments prevent a direct comparison.

### Alternate Qwen4 runtime on the same laptop

The [ToRc performance report](https://github.com/Rendeverance/ToRc/blob/main/PERFORMANCE.md) describes a different route to 30 tokens/s on Snapdragon. Its table measures Windows on an eight-core X1-26-100 mini PC with draft prediction. Its Qwen4 tests use a smaller quantization. It is not a measurement of GenieX running three devices together.

A Linux ARM64 test used [ToRc v0.1.17](https://github.com/Rendeverance/ToRc/releases/tag/v0.1.17), the [ISTA-DASLab GSQ-RCO IQ3_XXS file and Q8_0 n-gram table](https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF/tree/38e9fe264223145a2c0b52e77d569da0a1161e9f). Both files matched their published hashes. After conversion, the runtime's comparison against the GGUFs passed for 931 tensors and 10,496 expert packs. This quantization trades some precision for speed. It is separate from the GenieX UD-Q4_K_M model.

The server used eight pinned CPU workers on cores 0–7, a 16,384-token context, prompt blocks of 128, CPU fast mode, the model's own MTP drafts, temperature zero and thinking off. GPU and NPU access were absent. An isolated run generated a 128-token Python snippet at 31.61 tokens/s (26.37 including prompt processing) and a 74-token prose answer at 17.08 tokens/s (15.09 including prompt processing). The server accepted 102 of 114 proposed tokens for the code and only 38 of 105 for the prose. Both tests used the same target model. A high acceptance rate on predictable code does not establish typical speed on arbitrary requests. Peak chip temperature during that run was 61.2 °C.

The code prompt was “Write a Python function that merges two sorted lists in linear time. Include type hints and brief comments. Return only code.” The prose prompt was “Write exactly two sentences explaining why the sky is blue.” The limits were 128 and 80 output tokens. These throughput samples are not correctness tests of the code. Loading, integrity checks and weight layout can take around two minutes before the first request.

Three further warm runs through the installed service alternated prose and code without a full cooldown. The CPU quota fell from eight core equivalents to six at 62 °C. That version reduced it to four at 64 °C and recovered at 55 °C. A separate 66 °C application cutoff remains active. All hardware and firmware trip points stay enabled.

| Warm prompt | Generated tokens/s, three runs | Median generated tokens/s | Median including prompt |
|---|---|---:|---:|
| Python | 29.38, 22.64, 23.61 | 23.61 | 19.86 |
| Prose | 17.44, 19.19, 15.42 | 17.44 | 15.19 |

The warm tests peaked at 63.2 °C. The local API rejected missing authorization, browser origins and a different model ID. A tool-format check returned the expected function name and city argument. No tool ran.

### OpenCode after cooling changes

The first long CPU-only OpenCode request lost its stream when the model service exited. The cause was not recorded. The system stayed up. The workload's last recorded peak was 65.6 °C, and the independent system service observed 66.4 °C. These clocks and sensors are sampled independently.

The revised local guard records the model's exit reason, reduces CPU time at 62, 63 and 64 °C and limits sustained warm work to three core equivalents. It restores one step after two cool seconds at or below 55 °C. The cutoff stays at 66 °C. A cold OpenCode Build request then returned the expected arithmetic reply in 248 seconds. The workload guard recorded a 62.4 °C peak during that session through the end of the request. This includes OpenCode's initial context, which can take much longer than a short model-only question.

The final profile reached 26.32 generated tokens/s (22.64 end to end) when retesting the same 128-token Python example. Other 128-token samples were 23.94 for a Python cache, 17.68 for a Rust word counter and 13.45 for an explanation of search trees. The whole session peaked at 63.2 °C. No continuous 30 tokens/s claim is supported. Long three-device inference remains unverified. After over 14,000 complete reports, the EC transfer error count was zero.
