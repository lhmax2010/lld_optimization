#include <cstdio>
#include <cstring>
#include <dlfcn.h>

namespace onert::backend { class Backend; }

namespace {
constexpr auto train_path = "/usr/lib/nnfw/backend/libbackend_train.so";

void *lookup(void *handle, const char *name) {
    dlerror();
    auto *address = dlsym(handle, name);
    auto *error = dlerror();
    Dl_info provider{};
    if (!address || error || !dladdr(address, &provider) ||
        std::strcmp(provider.dli_fname, train_path)) {
        std::fprintf(stderr, "lookup %s: %s\n", name, error ? error : "unexpected provider");
        return nullptr;
    }
    return address;
}
}

int main() {
    auto *core = dlopen("libonert_core.so", RTLD_NOW | RTLD_LOCAL);
    if (!core) {
        std::fprintf(stderr, "dlopen core: %s\n", dlerror());
        return 1;
    }
    std::puts("core dlopen PASS");
    auto *train = dlopen(train_path, RTLD_NOW | RTLD_LOCAL);
    if (!train) {
        std::fprintf(stderr, "dlopen train: %s\n", dlerror());
        return 2;
    }
    std::puts("train dlopen RTLD_NOW|RTLD_LOCAL PASS");
    using onert::backend::Backend;
    auto create = reinterpret_cast<Backend *(*)()>(lookup(train, "onert_backend_create"));
    auto destroy = reinterpret_cast<void (*)(Backend *)>(lookup(train, "onert_backend_destroy"));
    if (!create || !destroy)
        return 3;
    auto *backend = create();
    if (!backend)
        return 4;
    std::puts("onert_backend_create PASS");
    destroy(backend);
    std::puts("onert_backend_destroy PASS");
    if (dlclose(train) || dlclose(core))
        return 5;
}
