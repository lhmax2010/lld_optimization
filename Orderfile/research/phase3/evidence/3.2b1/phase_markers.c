
/* Phase 3.2b-1 PoC: compiled in the same libavcodec and timestamp runtime. */
static volatile unsigned poc_phase;
#define DEFINE_MARKER(name, id) \
    void av_poc_phase_##name(void); \
    __attribute__((noinline)) void av_poc_phase_##name(void) { poc_phase = id; }
DEFINE_MARKER(open, 1)
DEFINE_MARKER(first_frame, 2)
DEFINE_MARKER(flush, 3)
DEFINE_MARKER(end, 4)
#undef DEFINE_MARKER
