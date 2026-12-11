#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <pthread.h>
#include <unistd.h>

extern "C" int invoke_callback(int (*callback)());

static std::atomic<int> destroyed{0};

[[noreturn, gnu::noinline]] static void throw_int() { throw 7; }

[[gnu::noinline]] static int catch_int() {
  try {
    throw_int();
  } catch (int) {
    return 11;
  } catch (...) {
    return 22;
  }
}

[[gnu::noinline]] static int catch_long() {
  try {
    throw_int();
  } catch (long) {
    return 11;
  } catch (...) {
    return 22;
  }
}

[[gnu::noinline]] static int same_a() {
  try {
    throw_int();
  } catch (int) {
    return 33;
  }
}

[[gnu::noinline]] static int same_b() {
  try {
    throw_int();
  } catch (int) {
    return 33;
  }
}

[[gnu::noinline]] static int callback_throw() {
  throw_int();
  return 0;
}

[[gnu::noinline]] static int catch_callback() {
  try {
    return invoke_callback(callback_throw);
  } catch (int) {
    return 44;
  }
}

struct Cleanup {
  ~Cleanup() { destroyed.fetch_add(1, std::memory_order_relaxed); }
};

[[gnu::noinline]] static void *worker(void *) {
  Cleanup cleanup;
  for (;;) {
    pthread_testcancel();
    usleep(1000);
  }
}

static int cancel_case() {
  pthread_t thread;
  if (pthread_create(&thread, nullptr, worker, nullptr))
    return 90;
  usleep(30000);
  if (pthread_cancel(thread))
    return 91;
  void *result = nullptr;
  if (pthread_join(thread, &result))
    return 92;
  std::printf("CANCEL=%d,%d\n", result == PTHREAD_CANCELED,
              destroyed.load(std::memory_order_relaxed));
  return result == PTHREAD_CANCELED && destroyed.load() == 1 ? 0 : 93;
}

[[gnu::noinline]] static void violate_noexcept() noexcept { throw_int(); }

static void on_terminate() noexcept {
  std::puts("TERMINATE=86");
  std::fflush(stdout);
  std::_Exit(86);
}

int main(int argc, char **argv) {
  if (argc == 2 && !std::strcmp(argv[1], "terminate")) {
    std::set_terminate(on_terminate);
    violate_noexcept();
  }
  if (argc == 2 && !std::strcmp(argv[1], "cancel"))
    return cancel_case();
  int a = catch_int(), b = catch_long(), c = same_a(), d = same_b();
  int e = catch_callback();
  std::printf("CATCH=%d,%d SAME=%d,%d CALLBACK=%d\n", a, b, c, d, e);
  return a == 11 && b == 22 && c == 33 && d == 33 && e == 44 ? 0 : 89;
}
