static volatile int sink;
__attribute__((noinline)) static int probe(int x) { return sink + x; }
int external_probe(int x) { return probe(x); }
