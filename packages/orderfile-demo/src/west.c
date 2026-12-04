static __attribute__((noinline)) int transform(int x) { return x * 5 - 7; }
static __attribute__((noinline)) int adjust(int x) { return x + 8; }
int west_route(int x) { return adjust(transform(x)); }
