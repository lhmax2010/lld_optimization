#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <vector>

#include <nnfw.h>
#include <nnfw_experimental.h>

namespace {
void check(NNFW_STATUS result, const char *stage) {
    if (result != NNFW_STATUS_NO_ERROR) {
        std::fprintf(stderr, "%s status=%d\n", stage, static_cast<int>(result));
        std::exit(2);
    }
}

std::size_t bytes(const nnfw_tensorinfo &info) {
    std::size_t element;
    switch (info.dtype) {
    case NNFW_TYPE_TENSOR_FLOAT32:
    case NNFW_TYPE_TENSOR_INT32: element = 4; break;
    case NNFW_TYPE_TENSOR_INT64: element = 8; break;
    case NNFW_TYPE_TENSOR_QUANT16_SYMM_SIGNED: element = 2; break;
    case NNFW_TYPE_TENSOR_QUANT8_ASYMM:
    case NNFW_TYPE_TENSOR_QUANT8_ASYMM_SIGNED:
    case NNFW_TYPE_TENSOR_BOOL:
    case NNFW_TYPE_TENSOR_UINT8: element = 1; break;
    default: std::exit(3);
    }
    if (info.rank > NNFW_MAX_RANK)
        std::exit(3);
    for (uint32_t i = 0; i < info.rank; ++i) {
        if (info.dims[i] <= 0 || element > (16u << 20) / static_cast<unsigned>(info.dims[i]))
            std::exit(3);
        element *= static_cast<unsigned>(info.dims[i]);
    }
    return element;
}

void dump(const std::vector<std::vector<unsigned char>> &outputs) {
    auto *out = std::fopen("result.bin", "wb");
    if (!out)
        std::exit(4);
    for (const auto &value : outputs)
        if (std::fwrite(value.data(), 1, value.size(), out) != value.size())
            std::exit(4);
    if (std::fclose(out))
        std::exit(4);
}

void inference(nnfw_session *session, const char *backend) {
    check(nnfw_set_available_backends(session, backend), "set_available_backends");
    check(nnfw_prepare(session), "prepare");
    uint32_t inputs{}, outputs{};
    check(nnfw_input_size(session, &inputs), "input_size");
    check(nnfw_output_size(session, &outputs), "output_size");
    if (!inputs || !outputs)
        std::exit(3);
    std::vector<std::vector<unsigned char>> input(inputs), output(outputs);
    for (uint32_t i = 0; i < inputs; ++i) {
        nnfw_tensorinfo info{};
        check(nnfw_input_tensorinfo(session, i, &info), "input_tensorinfo");
        input[i].resize(bytes(info));
        check(nnfw_set_input(session, i, info.dtype, input[i].data(), input[i].size()), "set_input");
    }
    for (uint32_t i = 0; i < outputs; ++i) {
        nnfw_tensorinfo info{};
        check(nnfw_output_tensorinfo(session, i, &info), "output_tensorinfo");
        output[i].resize(bytes(info));
        check(nnfw_set_output(session, i, info.dtype, output[i].data(), output[i].size()), "set_output");
    }
    check(nnfw_run(session), "run");
    dump(output);
    std::printf("inference %s PASS (%u tensors)\n", backend, outputs);
}

void training(nnfw_session *session) {
    nnfw_train_info info{};
    info.num_of_trainable_ops = NNFW_TRAIN_TRAINABLE_ALL;
    check(nnfw_train_set_traininfo(session, &info), "train_set_traininfo");
    check(nnfw_train_prepare(session), "train_prepare");
    uint32_t inputs{}, outputs{};
    check(nnfw_input_size(session, &inputs), "train input_size");
    check(nnfw_output_size(session, &outputs), "train output_size");
    if (!inputs || !outputs)
        std::exit(3);
    std::vector<std::vector<unsigned char>> input(inputs), expected(outputs), losses(outputs);
    for (uint32_t i = 0; i < inputs; ++i) {
        nnfw_tensorinfo tensor{};
        check(nnfw_input_tensorinfo(session, i, &tensor), "train input_tensorinfo");
        input[i].resize(bytes(tensor));
        check(nnfw_train_set_input(session, i, input[i].data(), &tensor), "train_set_input");
    }
    for (uint32_t i = 0; i < outputs; ++i) {
        nnfw_tensorinfo tensor{};
        check(nnfw_output_tensorinfo(session, i, &tensor), "train output_tensorinfo");
        expected[i].resize(bytes(tensor));
        check(nnfw_train_set_expected(session, i, expected[i].data(), &tensor), "train_set_expected");
    }
    check(nnfw_train(session, true), "train step");
    for (uint32_t i = 0; i < outputs; ++i) {
        float value{};
        check(nnfw_train_get_loss(session, i, &value), "train_get_loss");
        losses[i].resize(sizeof(value));
        std::memcpy(losses[i].data(), &value, sizeof(value));
    }
    dump(losses);
    std::puts("train step PASS");
}
}

int main(int argc, char **argv) {
    if (argc != 3)
        return 64;
    nnfw_session *session = nullptr;
    check(nnfw_create_session(&session), "create_session");
    check(nnfw_load_model_from_file(session, argv[2]), "load_model_from_file");
    if (std::strcmp(argv[1], "train") == 0)
        training(session);
    else
        inference(session, argv[1]);
    check(nnfw_close_session(session), "close_session");
}
