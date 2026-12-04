/* File-specific residency and wait4 accounting for an isolated FFmpeg run. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int residency(const char *label, const char *path, int warm)
{
    struct stat info;
    int fd = open(path, O_RDONLY);
    if (fd < 0 || fstat(fd, &info) || info.st_size <= 0) {
        perror(path);
        if (fd >= 0) close(fd);
        return -1;
    }

    int advice = 0;
    if (warm) {
        char chunk[65536];
        ssize_t got;
        do {
            got = read(fd, chunk, sizeof(chunk));
        } while (got > 0 || (got < 0 && errno == EINTR));
        if (got < 0) advice = errno;
    } else {
        advice = fsync(fd) ? errno : posix_fadvise(fd, 0, 0, POSIX_FADV_DONTNEED);
    }

    size_t length = info.st_size;
    size_t page = sysconf(_SC_PAGESIZE);
    size_t total = (length - 1) / page + 1;
    unsigned char *states = calloc(total, 1);
    void *area = mmap(NULL, length, PROT_NONE, MAP_PRIVATE, fd, 0);
    size_t present = 0;
    int valid = -1;
    if (states && area != MAP_FAILED && !mincore(area, length, states)) {
        for (size_t i = 0; i < total; ++i) present += states[i] & 1;
        valid = !advice && present == (warm ? total : 0);
        printf("residency %s %zu %zu %d\n", label, present, total, advice);
    } else {
        perror("mincore");
    }
    if (area != MAP_FAILED) munmap(area, length);
    free(states);
    close(fd);
    return valid;
}

static uint64_t clock_ns(void)
{
    struct timespec value;
    if (clock_gettime(CLOCK_MONOTONIC, &value)) {
        perror("clock_gettime");
        exit(2);
    }
    return (uint64_t)value.tv_sec * 1000000000 + value.tv_nsec;
}

static uint64_t micros(struct timeval value)
{
    return (uint64_t)value.tv_sec * 1000000 + value.tv_usec;
}

int main(int argc, char **argv)
{
    if (argc < 5 || (strcmp(argv[1], "cold") && strcmp(argv[1], "warm"))) return 2;
    int warm = !strcmp(argv[1], "warm");
    int codec = residency("codec", argv[2], warm);
    int media = residency("media", argv[3], warm);
    if (codec != 1 || media != 1) {
        fflush(stdout);
        return 3;
    }

    cpu_set_t affinity;
    if (!sched_getaffinity(0, sizeof(affinity), &affinity)) {
        printf("affinity");
        for (int cpu = 0; cpu < CPU_SETSIZE; ++cpu) {
            if (CPU_ISSET(cpu, &affinity)) printf(" %d", cpu);
        }
        puts("");
    }
    printf("page_size %ld\n", sysconf(_SC_PAGESIZE));
    fflush(stdout);
    uint64_t begin = clock_ns();
    pid_t pid = fork();
    if (pid < 0) {
        perror("fork");
        return 2;
    }
    if (pid == 0) {
        execv(argv[4], &argv[4]);
        perror("execv");
        _exit(127);
    }
    struct rusage usage;
    int status;
    pid_t done;
    do {
        done = wait4(pid, &status, 0, &usage);
    } while (done < 0 && errno == EINTR);
    uint64_t elapsed = clock_ns() - begin;
    if (done != pid) {
        perror("wait4");
        return 2;
    }
    int code = WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
    printf("bench_start_ns %llu\n", (unsigned long long)begin);
    printf("metrics %llu %llu %llu %ld %ld %ld %d\n",
           (unsigned long long)elapsed, (unsigned long long)micros(usage.ru_utime),
           (unsigned long long)micros(usage.ru_stime), usage.ru_majflt,
           usage.ru_minflt, usage.ru_maxrss, code);
    return code;
}
