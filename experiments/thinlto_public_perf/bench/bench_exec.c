#define _GNU_SOURCE
#include <inttypes.h>
#include <stdint.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static uint64_t ns(void) {
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t)) abort();
  return (uint64_t)t.tv_sec * UINT64_C(1000000000) + t.tv_nsec;
}

int main(int argc, char **argv) {
  if (argc < 2) return 2;
  uint64_t start = ns();
  pid_t child = fork();
  if (child < 0) return 2;
  if (child == 0) {
    if (setpgid(0, 0) || prctl(PR_SET_PDEATHSIG, SIGKILL)) _exit(127);
    execvp(argv[1], argv + 1);
    _exit(127);
  }
  struct rusage ru = {0};
  int status = 0;
  int timed_out = 0;
  for (;;) {
    pid_t done = wait4(child, &status, WNOHANG, &ru);
    if (done == child) break;
    if (done < 0) return 2;
    if (ns() - start >= UINT64_C(30000000000)) {
      timed_out = 1;
      kill(-child, SIGTERM);
      struct timespec grace = {.tv_sec = 2, .tv_nsec = 0};
      nanosleep(&grace, NULL);
      kill(-child, SIGKILL);
      if (wait4(child, &status, 0, &ru) < 0) return 2;
      break;
    }
    struct timespec tick = {.tv_sec = 0, .tv_nsec = 50000000};
    nanosleep(&tick, NULL);
  }
  /* Clear any child-owned process group after the direct child exits. */
  kill(-child, SIGTERM);
  uint64_t elapsed = ns() - start;
  int code = timed_out ? 124 :
             (WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status));
  printf("BENCH_EXEC elapsed_ns=%" PRIu64 " user_us=%ld system_us=%ld "
         "minor_faults=%ld major_faults=%ld maxrss_kib=%ld exit=%d\n",
         elapsed,
         ru.ru_utime.tv_sec * 1000000L + ru.ru_utime.tv_usec,
         ru.ru_stime.tv_sec * 1000000L + ru.ru_stime.tv_usec,
         ru.ru_minflt, ru.ru_majflt, ru.ru_maxrss, code);
  return code;
}
