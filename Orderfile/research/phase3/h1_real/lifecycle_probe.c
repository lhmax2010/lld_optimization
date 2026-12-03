#define _GNU_SOURCE
#include <dlfcn.h>
#include <link.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct query {
    const char *path;
    unsigned matches;
};

static int match_dso(struct dl_phdr_info *info, size_t size, void *data)
{
    (void)size;
    struct query *query = data;
    if (strcmp(info->dlpi_name, query->path) == 0)
        ++query->matches;
    return 0;
}

static unsigned loaded(const char *path)
{
    struct query query = { .path = path };
    dl_iterate_phdr(match_dso, &query);
    return query.matches;
}

static void check(int good, const char *why)
{
    if (!good) {
        fprintf(stderr, "%s\n", why);
        exit(1);
    }
}

static void *open_and_probe(const char *path)
{
    check(loaded(path) == 0, "DSO already mapped before dlopen");
    void *handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!handle) {
        fprintf(stderr, "dlopen: %s\n", dlerror());
        exit(1);
    }
    check(loaded(path) == 1, "expected one target DSO in link map");
    unsigned (*version)(void) = (unsigned (*)(void))dlsym(handle, "avcodec_version");
    const void *(*find_decoder)(const char *) =
        (const void *(*)(const char *))dlsym(handle, "avcodec_find_decoder_by_name");
    Dl_info owner;
    check(version && find_decoder && dladdr((void *)version, &owner) &&
          strcmp(owner.dli_fname, path) == 0, "unexpected codec symbol owner");
    check((version() >> 16) == 62 && find_decoder("h264") != NULL, "codec API probe failed");
    return handle;
}

int main(int argc, char **argv)
{
    check(argc == 2, "usage: lifecycle_probe /path/to/libavcodec.so.62");
    check(setvbuf(stdout, NULL, _IONBF, 0) == 0, "cannot configure stdout");
    const char *path = argv[1];
    for (unsigned attempt = 1; attempt <= 2; ++attempt) {
        void *handle = open_and_probe(path);
        printf("cycle=%u opened=1 api=PASS\n", attempt);
        check(dlclose(handle) == 0, "dlclose failed");
        check(loaded(path) == 0, "target DSO still in the link map after dlclose");
        printf("cycle=%u closed=1 link_map_absent=1\n", attempt);
    }
    (void)open_and_probe(path);
    puts("cycle=3 opened=1 api=PASS finalize_at_exit=1");
    return 0;
}
