#include <dlfcn.h>
#include <stdio.h>

int main(int argc, char **argv)
{
    int failed = 0;

    for (int i = 1; i < argc; ++i) {
        void *handle = dlopen(argv[i], RTLD_NOW | RTLD_LOCAL);
        if (handle == NULL) {
            fprintf(stderr, "FAIL %s %s\n", argv[i], dlerror());
            failed = 1;
        } else {
            printf("PASS %s\n", argv[i]);
        }
    }
    return failed;
}
