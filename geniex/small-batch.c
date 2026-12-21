// SPDX-License-Identifier: GPL-2.0-only
// Local adapter for the GenieX v0.13.0 C SDK. The server omits the
// physical batch field offered by the CLI's "infer" command.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
#include "geniex.h"
typedef int32_t (*create_fn)(const geniex_LlmCreateInput *, geniex_LLM **);
int32_t geniex_llm_create(const geniex_LlmCreateInput *in, geniex_LLM **out) {
    create_fn create = (create_fn)dlsym(RTLD_NEXT, "geniex_llm_create");
    if (!create || !in || !out || !in->model_path || !in->device_id)
        return GENIEX_ERROR_COMMON_INVALID_INPUT;
    const char *path = strrchr(in->model_path, '/');
    if (!path || strcmp(path + 1, "Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf") ||
        (strcmp(in->device_id, "HTP0,GPUOpenCL") && strcmp(in->device_id, "GPUOpenCL")) ||
        in->config.n_ctx != 16384 || in->config.n_gpu_layers != 4 ||
        in->config.n_batch || in->config.n_ubatch || !in->config.no_repack)
        return GENIEX_ERROR_COMMON_INVALID_INPUT;
    geniex_LlmCreateInput adjusted = *in;
    adjusted.config.n_batch = 128;
    adjusted.config.n_ubatch = 128;
    fprintf(stderr, "Qwen4 local SDK settings n_batch=128 n_ubatch=128\n");
    return create(&adjusted, out);
}
