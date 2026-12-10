/* Fixed-input ARM division benchmark. One division per timed iteration.
 * The operand table is populated from a runtime seed before timing. */
#define _GNU_SOURCE
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

enum { TABLE = 1024 };
struct operands {
  uint32_t ua, ub;
  int32_t sa, sb;
  uint64_t qa, qb;
};
static struct operands input[TABLE];
static volatile uint64_t retained;

static uint32_t next(uint32_t *state) {
  uint32_t x = *state;
  x ^= x << 13;
  x ^= x >> 17;
  x ^= x << 5;
  return *state = x;
}

static uint64_t ns_now(void) {
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC_RAW, &t)) {
    perror("clock_gettime");
    exit(2);
  }
  return (uint64_t)t.tv_sec * UINT64_C(1000000000) + t.tv_nsec;
}

int main(int argc, char **argv) {
  if (argc != 3) {
    fprintf(stderr, "usage: div-bench iterations seed\n");
    return 2;
  }
  char *end;
  unsigned long n = strtoul(argv[1], &end, 10);
  if (*end || n < TABLE || n > 20000000UL) return 2;
  uint32_t state = (uint32_t)strtoul(argv[2], &end, 10);
  if (*end || !state) return 2;
  for (unsigned i = 0; i < TABLE; ++i) {
    uint32_t a = next(&state), b = next(&state);
    input[i].ua = a;
    input[i].ub = (b & 65535U) + 1U;
    input[i].sa = (int32_t)(next(&state) >> 1);
    if (next(&state) & 1U) input[i].sa = -input[i].sa;
    input[i].sb = (int32_t)((next(&state) & 32767U) + 1U);
    if (next(&state) & 1U) input[i].sb = -input[i].sb;
    input[i].qa = ((uint64_t)next(&state) << 32) | next(&state);
    input[i].qb = ((uint64_t)(next(&state) & 65535U) << 16) |
                  (next(&state) & 65535U) | 1U;
  }
  uint64_t u = 0, s = 0, q = 0;
  uint64_t t0 = ns_now();
  for (unsigned long i = 0; i < n; ++i) {
    struct operands *v = &input[i & (TABLE - 1)];
    u += v->ua / v->ub;
  }
  uint64_t t1 = ns_now();
  for (unsigned long i = 0; i < n; ++i) {
    struct operands *v = &input[i & (TABLE - 1)];
    s += (uint64_t)(int64_t)(v->sa / v->sb);
  }
  uint64_t t2 = ns_now();
  for (unsigned long i = 0; i < n; ++i) {
    struct operands *v = &input[i & (TABLE - 1)];
    q += v->qa / v->qb;
  }
  uint64_t t3 = ns_now();
  retained = u ^ s ^ q;
  printf("u32_ns=%.6f s32_ns=%.6f u64_ns=%.6f u=%" PRIu64
         " s=%" PRIu64 " q=%" PRIu64 " checksum=%" PRIu64 "\n",
         (double)(t1 - t0) / n, (double)(t2 - t1) / n,
         (double)(t3 - t2) / n, u, s, q, retained);
  return 0;
}
