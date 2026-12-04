/* Common benchmark overlay, never linked into a measured codec. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>

struct AVCodecContext;
struct AVFrame;
typedef int (*receive_fn)(struct AVCodecContext *, struct AVFrame *);
static receive_fn original;
static unsigned have_frame;

int avcodec_receive_frame(struct AVCodecContext *ctx, struct AVFrame *frame)
{
    receive_fn receive = __atomic_load_n(&original, __ATOMIC_ACQUIRE);
    if (!receive) {
        receive = (receive_fn)dlsym(RTLD_NEXT, "avcodec_receive_frame");
        if (!receive) {
            fputs("frame-clock symbol resolution failed\n", stderr);
            return -38;
        }
        __atomic_store_n(&original, receive, __ATOMIC_RELEASE);
    }
    int status = receive(ctx, frame);
    if (!status && !__atomic_exchange_n(&have_frame,1,__ATOMIC_RELAXED)) {
        struct timespec now;
        if (!clock_gettime(CLOCK_MONOTONIC,&now)) {
            uint64_t value = (uint64_t)now.tv_sec * 1000000000 + now.tv_nsec;
            fprintf(stderr,"first-frame-clock %llu\n",(unsigned long long)value);
        }
    }
    return status;
}
