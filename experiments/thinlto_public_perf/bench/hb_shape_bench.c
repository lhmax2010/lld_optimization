#include <hb.h>
#include <hb-ot.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>

/* Fixed-workload library benchmark. Build once, run with each private DSO. */
static const char text[] = "مرحبا بالعالم، هذا اختبار لتشكيل النص العربي. "
                           "Hello, ThinLTO and HarfBuzz!";

static uint64_t ns(void) {
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t)) abort();
  return (uint64_t)t.tv_sec * UINT64_C(1000000000) + t.tv_nsec;
}

int main(int argc, char **argv) {
  if (argc != 3) {
    fprintf(stderr, "usage: %s font.ttf iterations\n", argv[0]);
    return 2;
  }
  long count = strtol(argv[2], NULL, 10);
  if (count < 1 || count > 1000000) return 2;
  FILE *f = fopen(argv[1], "rb");
  if (!f) return 2;
  if (fseek(f, 0, SEEK_END)) return 2;
  long size = ftell(f);
  if (size <= 0 || fseek(f, 0, SEEK_SET)) return 2;
  char *data = malloc((size_t)size);
  if (!data || fread(data, 1, (size_t)size, f) != (size_t)size) return 2;
  fclose(f);
  hb_blob_t *blob = hb_blob_create(data, (unsigned)size,
                                   HB_MEMORY_MODE_READONLY, data, free);
  hb_face_t *face = hb_face_create(blob, 0);
  hb_font_t *font = hb_font_create(face);
  hb_ot_font_set_funcs(font);
  hb_font_set_scale(font, 1000, 1000);
  hb_buffer_t *buffer = hb_buffer_create();
  uint64_t checksum = 0;
  struct rusage before, after;
  if (getrusage(RUSAGE_SELF, &before)) abort();
  uint64_t start = ns();
  for (long i = 0; i < count; ++i) {
    hb_buffer_clear_contents(buffer);
    hb_buffer_add_utf8(buffer, text, -1, 0, -1);
    hb_buffer_guess_segment_properties(buffer);
    hb_shape(font, buffer, NULL, 0);
    unsigned n = 0;
    hb_glyph_info_t *info = hb_buffer_get_glyph_infos(buffer, &n);
    hb_glyph_position_t *pos = hb_buffer_get_glyph_positions(buffer, NULL);
    checksum += n;
    for (unsigned j = 0; j < n; ++j)
      checksum += info[j].codepoint + (uint32_t)pos[j].x_advance;
  }
  uint64_t elapsed = ns() - start;
  if (getrusage(RUSAGE_SELF, &after)) abort();
  long user_us = (after.ru_utime.tv_sec - before.ru_utime.tv_sec) * 1000000L +
                 (after.ru_utime.tv_usec - before.ru_utime.tv_usec);
  long sys_us = (after.ru_stime.tv_sec - before.ru_stime.tv_sec) * 1000000L +
                (after.ru_stime.tv_usec - before.ru_stime.tv_usec);
  printf("iterations=%ld elapsed_ns=%" PRIu64 " user_us=%ld system_us=%ld "
         "minor_faults=%ld major_faults=%ld checksum=%" PRIu64 "\n",
         count, elapsed, user_us, sys_us,
         after.ru_minflt - before.ru_minflt,
         after.ru_majflt - before.ru_majflt, checksum);
  hb_buffer_destroy(buffer);
  hb_font_destroy(font);
  hb_face_destroy(face);
  hb_blob_destroy(blob);
  return 0;
}
