#ifdef TRAIN
#define STAGE
#else
#define STAGE __attribute__((noinline))
#endif
static STAGE int transform(int x) { return x * 3 + 11; }
static __attribute__((noinline)) int adjust(int x) { return x - 4; }
int east_route(int x) { return adjust(transform(x)); }
