#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
    if (argc != 4) return 2;
    void *dso = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!dso) {
        fprintf(stderr, "%s\n", dlerror());
        return 3;
    }
    int (*east)(int) = dlsym(dso, "east_route");
    int (*west)(int) = dlsym(dso, "west_route");
    if (!east || !west) return 4;
    int x = atoi(argv[3]);
    if (strcmp(argv[2], "east") == 0)
        printf("%d\n", east(x));
    else if (strcmp(argv[2], "west") == 0)
        printf("%d\n", west(x));
    else if (strcmp(argv[2], "held-out") == 0)
        printf("%d %d\n", west(x), east(x));
    else
        return 5;
    // Keep the instrumented DSO loaded until its process-exit profile callback runs.
    return 0;
}
