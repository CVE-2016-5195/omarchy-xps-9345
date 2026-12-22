# Qwen4 35B on the XPS 13 9345: what is fastest

Measured on 22 December 2026 on one 64 GB X1E80100 laptop with kernel `7.3.6-47-omarchy`, the [memory fix](../memory/README.md) and [early fans](../cooling/README.md#early-fans). All rows use the same [GSQ-RCO IQ3_XXS](https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF) model, temperature zero, thinking off and draft prediction on. **These are single runs**, so treat differences of a few percent as noise.

**Short answer:** use the CPU for writing and the NPU for reading prompts. The GPU did not help this model.

| Setup | Reading long prompts | Writing, 12 coding tasks | Tasks passed |
|---|---:|---:|---:|
| ToRc v0.1.17, CPU, 10 threads | 77–91 tok/s | 30.0 tok/s | 12 of 12 |
| ToRc v0.1.17, CPU + NPU | 161–187 tok/s | 32.5 tok/s | 11 of 12 |
| ToRc v0.1.17, CPU + GPU | 77–89 tok/s | not run | not run |
| Qwen4Snap35B `5c92aaa`, CPU, 10 pinned threads | 91–110 tok/s | about 30 tok/s | 11 of 12 |

Long prompts were about 3,000 to 11,500 tokens (up to 8,000 on the NPU). The one failed task was the same expression parser with the same error in both cases, so it does not show that the NPU makes answers worse. Twelve tasks are too few to rank quality.

## Can the CPU, GPU and NPU share the layers?

They can, but it was not faster here.

- **Writing** is one token at a time and limited mostly by memory, which all three processors share. Moving layers adds waiting between processors. An earlier [three-processor run](HARDWARE.md#short-combined-requests) of a larger Q4_K_M file wrote about 5 tok/s, and the CPU alone was faster.
- **Reading** has large blocks of work, which suits the NPU. In ToRc, the NPU handles dense products while the CPU does the rest at the same time.
- **The GPU** can take part of the attention work in ToRc. On this laptop the engine timed both options on a long prompt and switched the GPU off: "the CPU alone measured faster than the CPU and this GPU together". [ToRc's own tables](https://github.com/Rendeverance/ToRc/blob/main/PERFORMANCE.md) also show no gain for Qwen4 on a smaller Adreno. They do show a gain for Qwen3.6 on prompts of about 8,000 tokens and more.

## NPU notes for Linux

The NPU needs the CDSP work in the [hardware notes](HARDWARE.md#building-private-candidates). It is not a stock Omarchy feature.

- **Leave room in NPU memory.** With `TORC_NPU_MAX_MB=2048` and blocks of 2,048 tokens, the first 3,000-token prompt failed to map one more 136 MB buffer, and the engine moved to the CPU for the rest of the session. `TORC_NPU_MAX_MB=1536` with `TORC_BLOCK=1024` worked for the whole session of about 35,000 prompt tokens. Test a long prompt at startup: short ones pass either way.
- **Close the session normally.** `torc-server` has no clean shutdown, and killing a process with NPU work pending can leave the processor unusable until a restart. [clean-exit.c](../npu/clean-exit.c) is a small `LD_PRELOAD` library that turns SIGTERM into a normal exit. Send SIGTERM only when `/slots` reports the server idle.
- **One session per full power-off** is still the rule on this laptop. Two earlier reconnects crashed the compute DSP.

## Another engine worth watching

[Qwen4Snap35B](https://github.com/abliter8-ai/Qwen4Snap35B) is a fork of ik_llama.cpp for this model on Snapdragon X under Linux. Its author reports about 275 tok/s reading and 43 writing on an eight-core mini PC, with two NPU processes, a patched FastRPC library and the memlat governor. **Only its CPU part was tested here.** It read long prompts about 20% faster than ToRc on the CPU and wrote at about the same speed.

Pin its threads and leave spare cores. With 10 unpinned threads limited to 10 cores it wrote at only 4 to 6 tok/s. With `OMP_PROC_BIND=true` and `OMP_PLACES={0}:10` and all 12 cores allowed, it reached about 30.
