#define _GNU_SOURCE
#include <dlfcn.h>
#include <execinfo.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int callbacks;

static const char *module_name(const char *path) {
  if (!path)
    return "UNKNOWN";
  const char *last = strrchr(path, '/');
  return last ? last + 1 : path;
}

static void on_log(void *category, int level, const char *file,
                   const char *function, int line, void *object,
                   void *message, void *user_data) {
  (void)category; (void)level; (void)file; (void)function;
  (void)line; (void)object; (void)message; (void)user_data;
  ++callbacks;
  if (callbacks != 1)
    return;
  void *frames[64];
  int count = backtrace(frames, 64);
  printf("FRAMES=%d\nMODULES=", count);
  for (int i = 0; i < count; ++i) {
    Dl_info info;
    const char *name = dladdr(frames[i], &info) ? module_name(info.dli_fname) : "UNKNOWN";
    printf("%s%s", i ? "," : "", name);
  }
  puts("");
  fflush(stdout);
}

static void *required(void *handle, const char *name) {
  void *symbol = dlsym(handle, name);
  if (!symbol) {
    fprintf(stderr, "missing symbol %s: %s\n", name, dlerror());
    exit(2);
  }
  return symbol;
}

int main(void) {
  void *handle = dlopen("/opt/usr/lib/libgstreamer-1.0.so.0", RTLD_NOW | RTLD_LOCAL);
  if (!handle) {
    fprintf(stderr, "dlopen failed: %s\n", dlerror());
    return 2;
  }
  void (*gst_init)(int *, char ***) = required(handle, "gst_init");
  void (*set_active)(int) = required(handle, "gst_debug_set_active");
  void *(*new_category)(const char *, int, const char *) =
      required(handle, "_gst_debug_category_new");
  void (*set_threshold)(void *, int) = required(handle, "gst_debug_category_set_threshold");
  void (*add_log)(void (*)(void *, int, const char *, const char *, int, void *, void *, void *),
                  void *, void (*)(void *)) = required(handle, "gst_debug_add_log_function");
  void (*debug_log)(void *, int, const char *, const char *, int, void *, const char *, ...) =
      required(handle, "gst_debug_log");
  gst_init(NULL, NULL);
  set_active(1);
  void *category = new_category("ehabi-backtrace-probe", 0, "backtrace comparison");
  if (!category)
    return 3;
  set_threshold(category, 7);
  add_log(on_log, NULL, NULL);
  debug_log(category, 5, __FILE__, __func__, __LINE__, NULL,
            "ehabi-backtrace-marker");
  printf("CALLBACKS=%d\n", callbacks);
  dlclose(handle);
  return callbacks ? 0 : 4;
}
