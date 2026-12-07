#define _GNU_SOURCE
#include <dlfcn.h>
#include <link.h>
#include <stdio.h>

int main(int argc, char **argv) {
  if (argc != 3)
    return 2;
  void *phone = dlopen(argv[1], RTLD_NOW | RTLD_GLOBAL);
  if (!phone) {
    fprintf(stderr, "phone dlopen: %s\n", dlerror());
    return 1;
  }
  for (int i = 0; i < 3; ++i) {
    void *geo = dlopen(argv[2], RTLD_NOW | RTLD_LOCAL);
    if (!geo) {
      fprintf(stderr, "geocoding dlopen: %s\n", dlerror());
      return 1;
    }
    struct link_map *map = 0;
    if (dlinfo(geo, RTLD_DI_LINKMAP, &map) || !map)
      return 1;
    printf("PASS round=%d geocoding=%s bias=%lx\n", i, map->l_name,
           (unsigned long)map->l_addr);
    if (dlclose(geo))
      return 1;
  }
  if (dlclose(phone))
    return 1;
  return 0;
}
