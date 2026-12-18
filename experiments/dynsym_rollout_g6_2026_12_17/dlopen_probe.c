#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>

static const char prefix[] = "/variant/usr/lib/tizen-extensions-crosswalk/common/";

static void *open_module(const char *name, int flags, char *path, size_t capacity)
{
    int n = snprintf(path, capacity, "%s%s", prefix, name);
    if (n < 0 || (size_t)n >= capacity)
        return NULL;
    return dlopen(path, flags);
}

int main(void)
{
    const char *preloads[] = {"libtizen.so", "libtizen_application.so", "libtizen_utils.so"};
    char path[512];
    for (size_t i = 0; i < sizeof(preloads) / sizeof(preloads[0]); ++i) {
        if (!open_module(preloads[i], RTLD_NOW | RTLD_GLOBAL, path, sizeof(path))) {
            fprintf(stderr, "preload FAIL %s: %s\n", preloads[i], dlerror());
            return 2;
        }
        printf("preload PASS %s\n", preloads[i]);
    }
    FILE *list = fopen("/leaf-targets.txt", "r");
    if (!list)
        return 3;
    char name[256];
    unsigned attempted = 0, passed = 0;
    while (fgets(name, sizeof(name), list)) {
        name[strcspn(name, "\r\n")] = '\0';
        ++attempted;
        void *handle = open_module(name, RTLD_NOW | RTLD_LOCAL, path, sizeof(path));
        if (!handle) {
            printf("leaf FAIL %s: %s\n", name, dlerror());
            continue;
        }
        dlerror();
        void *address = dlsym(handle, "XW_Initialize");
        const char *error = dlerror();
        Dl_info info = {0};
        if (error || !address || !dladdr(address, &info) || strcmp(info.dli_fname, path)) {
            printf("leaf FAIL %s: %s\n", name, error ? error : "XW_Initialize provider mismatch");
            continue;
        }
        ++passed;
        printf("leaf PASS %s\n", name);
    }
    fclose(list);
    printf("total %u/%u\n", passed, attempted);
    return attempted == 40 && passed == attempted ? 0 : 1;
}
