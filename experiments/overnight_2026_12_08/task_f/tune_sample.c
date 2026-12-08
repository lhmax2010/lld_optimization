// Fixed small codegen sample. No device timing is inferred from this source.
unsigned sum_bytes(const unsigned char *p, unsigned n) {
  unsigned sum = 0;
  for (unsigned i = 0; i < n; ++i) sum += p[i];
  return sum;
}

unsigned find_tag(const unsigned char *p, unsigned n, unsigned char tag) {
  for (unsigned i = 0; i < n; ++i) if (p[i] == tag) return i + 1;
  return 0;
}

void blend(unsigned char *dst, const unsigned char *src, unsigned n) {
  for (unsigned i = 0; i < n; ++i)
    dst[i] = (unsigned char)(((unsigned)dst[i] * 3 + src[i]) >> 2);
}
