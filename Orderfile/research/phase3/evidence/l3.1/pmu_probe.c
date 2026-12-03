#define _GNU_SOURCE
#include <errno.h>
#include <inttypes.h>
#include <linux/perf_event.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <unistd.h>

struct event_case {
    const char *name;
    uint32_t type;
    uint64_t config;
};

static void probe(const struct event_case *event) {
    struct perf_event_attr attr = {0};
    attr.size = sizeof(attr);
    attr.type = event->type;
    attr.config = event->config;
    attr.disabled = 1;
    attr.exclude_kernel = 1;
    attr.exclude_hv = 1;
    attr.read_format = PERF_FORMAT_TOTAL_TIME_ENABLED | PERF_FORMAT_TOTAL_TIME_RUNNING;
    const long fd = syscall(SYS_perf_event_open, &attr, 0, -1, -1, PERF_FLAG_FD_CLOEXEC);
    if (fd < 0) {
        const int error = errno;
        printf("%s\tOPEN_ERROR\t%d\t%s\n", event->name, error, strerror(error));
        return;
    }
    uint64_t counts[3] = {0};
    if (ioctl((int)fd, PERF_EVENT_IOC_ENABLE, 0) < 0) {
        printf("%s\tENABLE_ERROR\t%d\n", event->name, errno);
        close((int)fd);
        return;
    }
    volatile uint32_t work = 1;
    for (unsigned i = 0; i < 100000u; ++i)
        work = 1664525u * work + 1013904223u;
    ioctl((int)fd, PERF_EVENT_IOC_DISABLE, 0);
    const ssize_t n = read((int)fd, counts, sizeof(counts));
    if (n != sizeof(counts)) {
        printf("%s\tREAD_ERROR\t%zd\t%d\n", event->name, n, errno);
    } else {
        printf("%s\tOPEN_OK\t%" PRIu64 "\t%" PRIu64 "\t%" PRIu64 "\n",
               event->name, counts[0], counts[1], counts[2]);
    }
    close((int)fd);
}

int main(void) {
    const uint64_t read_miss = ((uint64_t)PERF_COUNT_HW_CACHE_OP_READ << 8) |
                               ((uint64_t)PERF_COUNT_HW_CACHE_RESULT_MISS << 16);
    const struct event_case cases[] = {
        {"task-clock:u", PERF_TYPE_SOFTWARE, PERF_COUNT_SW_TASK_CLOCK},
        {"cycles:u", PERF_TYPE_HARDWARE, PERF_COUNT_HW_CPU_CYCLES},
        {"instructions:u", PERF_TYPE_HARDWARE, PERF_COUNT_HW_INSTRUCTIONS},
        {"L1-icache-load-misses:u", PERF_TYPE_HW_CACHE, PERF_COUNT_HW_CACHE_L1I | read_miss},
        {"iTLB-load-misses:u", PERF_TYPE_HW_CACHE, PERF_COUNT_HW_CACHE_ITLB | read_miss},
        {"minor-faults:u", PERF_TYPE_SOFTWARE, PERF_COUNT_SW_PAGE_FAULTS_MIN},
        {"major-faults:u", PERF_TYPE_SOFTWARE, PERF_COUNT_SW_PAGE_FAULTS_MAJ}
    };
    printf("event\tstate\tcount_or_errno\tenabled_ns_or_error\trunning_ns\n");
    for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); ++i)
        probe(&cases[i]);
    return 0;
}
