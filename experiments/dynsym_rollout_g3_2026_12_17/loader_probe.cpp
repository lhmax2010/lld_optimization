#include <cstdio>
#include <cstring>
#include <dlfcn.h>

#include "inference_engine_common.h"

using InferenceEngineInterface::Common::IInferenceEngineCommon;

namespace {
constexpr auto backend = "/variant/usr/lib/libinference-engine-tflite.so";
constexpr auto filter = "/image/usr/lib/nnstreamer/filters/libnnstreamer_filter_tensorflow2-lite.so";

bool infer(IInferenceEngineCommon &engine, const char *model) {
    int code = engine.SetTargetDevices(INFERENCE_TARGET_CPU);
    if (!code)
        code = engine.Load({model}, INFERENCE_MODEL_TFLITE);
    if (code) {
        std::fprintf(stderr, "configure/load model error: %d\n", code);
        return false;
    }
    IETensorBuffer inputs;
    IETensorBuffer outputs;
    if (engine.GetInputTensorBuffers(inputs) || engine.GetOutputTensorBuffers(outputs) ||
        inputs.empty() || outputs.empty()) {
        std::fputs("model tensor buffers unavailable\n", stderr);
        return false;
    }
    for (auto &[name, tensor] : inputs) {
        if (!tensor.buffer || !tensor.size)
            return false;
        std::memset(tensor.buffer, 0, tensor.size);
    }
    code = engine.Run(inputs, outputs);
    if (code) {
        std::fprintf(stderr, "run model error: %d\n", code);
        return false;
    }
    std::FILE *output = std::fopen("inference-output.bin", "wb");
    if (!output)
        return false;
    bool valid = true;
    for (const auto &[name, tensor] : outputs) {
        if (!tensor.buffer || !tensor.size ||
            std::fwrite(tensor.buffer, 1, tensor.size, output) != tensor.size) {
            valid = false;
            break;
        }
        std::printf("output %s %zu bytes\n", name.c_str(), tensor.size);
    }
    return std::fclose(output) == 0 && valid;
}

void *open_library(const char *path) {
    auto *handle = dlopen(path, RTLD_NOW | RTLD_GLOBAL);
    if (!handle)
        std::fprintf(stderr, "dlopen %s: %s\n", path, dlerror());
    return handle;
}

void *entry(void *handle, const char *name) {
    dlerror();
    void *ptr = dlsym(handle, name);
    const auto *error = dlerror();
    Dl_info owner{};
    if (error || !ptr || !dladdr(ptr, &owner) || std::strcmp(owner.dli_fname, backend)) {
        std::fprintf(stderr, "dlsym %s: %s\n", name, error ? error : "unexpected provider");
        return nullptr;
    }
    return ptr;
}
}

int main(int argc, char **argv) {
    if (argc < 2 || argc > 3)
        return 64;
    const bool first_filter = !std::strcmp(argv[1], "filter-first");
    const bool first_backend = !std::strcmp(argv[1], "backend-first");
    const bool alone = !std::strcmp(argv[1], "backend-only");
    if (!first_filter && !first_backend && !alone)
        return 64;
    auto *first = open_library(first_filter ? filter : backend);
    if (!first)
        return 1;
    auto *second = alone ? nullptr : open_library(first_filter ? backend : filter);
    if (!alone && !second)
        return 2;
    void *handle = first_filter ? second : first;
    auto init = reinterpret_cast<IInferenceEngineCommon *(*)()>(entry(handle, "EngineCommonInit"));
    auto destroy = reinterpret_cast<void (*)(IInferenceEngineCommon *)>(entry(handle, "EngineCommonDestroy"));
    if (!init || !destroy)
        return 3;
    auto *engine = init();
    if (!engine)
        return 4;
    std::puts("EngineCommonInit PASS");
    const bool valid = argc == 2 || infer(*engine, argv[2]);
    destroy(engine);
    std::puts("EngineCommonDestroy PASS");
    if (second && dlclose(second))
        return 5;
    if (dlclose(first))
        return 6;
    return valid ? 0 : 7;
}
