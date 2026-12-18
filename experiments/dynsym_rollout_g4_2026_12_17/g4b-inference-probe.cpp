#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <vector>

#include <nnfw.h>

namespace {
void check(NNFW_STATUS status, const char *stage) {
    if (status != NNFW_STATUS_NO_ERROR) {
        std::fprintf(stderr, "%s status=%d\n", stage, static_cast<int>(status));
        std::exit(2);
    }
}

std::size_t elements(nnfw_session *session, uint32_t index, bool input) {
    nnfw_tensorinfo info{};
    check(input ? nnfw_input_tensorinfo(session, index, &info)
                : nnfw_output_tensorinfo(session, index, &info), "tensorinfo");
    if (info.dtype != NNFW_TYPE_TENSOR_FLOAT32 || info.rank > NNFW_MAX_RANK)
        std::exit(3);
    std::size_t count = 1;
    for (uint32_t axis = 0; axis < info.rank; ++axis) {
        if (info.dims[axis] <= 0 || count > (4u << 20) / static_cast<unsigned>(info.dims[axis]))
            std::exit(3);
        count *= static_cast<unsigned>(info.dims[axis]);
    }
    return count;
}

void dump(const char *path, const std::vector<std::vector<float>> &tensors) {
    auto *out = std::fopen(path, "wb");
    if (!out)
        std::exit(4);
    for (const auto &tensor : tensors)
        if (std::fwrite(tensor.data(), sizeof(float), tensor.size(), out) != tensor.size())
            std::exit(4);
    if (std::fclose(out))
        std::exit(4);
}
}

int main(int argc, char **argv) {
    if (argc != 3 || (std::strcmp(argv[1], "cpu") && std::strcmp(argv[1], "ruy")))
        return 64;
    static_assert(sizeof(float) == 4);
    nnfw_session *session = nullptr;
    check(nnfw_create_session(&session), "create_session");
    check(nnfw_load_model_from_file(session, argv[2]), "load_model_from_file");
    check(nnfw_set_available_backends(session, argv[1]), "set_available_backends");
    check(nnfw_prepare(session), "prepare");
    uint32_t inputs{}, outputs{};
    check(nnfw_input_size(session, &inputs), "input_size");
    check(nnfw_output_size(session, &outputs), "output_size");
    if (!inputs || !outputs)
        return 3;
    std::vector<std::vector<float>> input(inputs), output(outputs);
    std::mt19937 rng(20261217);
    for (uint32_t i = 0; i < inputs; ++i) {
        input[i].resize(elements(session, i, true));
        // Use 24 random bits on a uniform float32 grid in [-1, 1).
        for (auto &value : input[i])
            value = static_cast<float>(rng() >> 8) * 0x1p-23f - 1.0f;
        check(nnfw_set_input(session, i, NNFW_TYPE_TENSOR_FLOAT32, input[i].data(),
                             input[i].size() * sizeof(float)), "set_input");
    }
    for (uint32_t i = 0; i < outputs; ++i) {
        output[i].resize(elements(session, i, false));
        check(nnfw_set_output(session, i, NNFW_TYPE_TENSOR_FLOAT32, output[i].data(),
                              output[i].size() * sizeof(float)), "set_output");
    }
    dump("input.bin", input);
    check(nnfw_run(session), "run");
    dump("result.bin", output);
    check(nnfw_close_session(session), "close_session");
    std::printf("inference %s PASS (%u tensors)\n", argv[1], outputs);
}
