/* Set and prove cache state only for two isolated files, then exec the measured decoder. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int cache_state(const char *kind, const char *name, int warm)
{
    int fd = open(name, O_RDONLY);
    struct stat st;
    if (fd < 0 || fstat(fd, &st) || st.st_size <= 0) return -1;
    if (warm) {
        char buf[65536];
        ssize_t got;
        do { got = read(fd, buf, sizeof(buf)); } while (got > 0);
        if (got < 0) return -1;
    }
    if (!warm && fsync(fd)) return -1;
    int advice = warm ? 0 : posix_fadvise(fd, 0, 0, POSIX_FADV_DONTNEED);
    size_t page = sysconf(_SC_PAGESIZE), length = st.st_size, count = (length + page - 1) / page;
    unsigned char *resident = calloc(count, 1);
    void *mem = mmap(NULL, length, PROT_NONE, MAP_PRIVATE, fd, 0);
    if (!resident || mem == MAP_FAILED || mincore(mem, length, resident)) return -1;
    size_t present = 0;
    for (size_t i = 0; i < count; ++i) present += resident[i] & 1;
    printf("%s=%zu/%zu advice_%s=%d\n", kind, present, count, kind, advice);
    munmap(mem, length);
    free(resident);
    close(fd);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc < 7) return 2;
    if (strcmp(argv[1], "cold") && strcmp(argv[1], "warm")) return 2;
    const int warm = !strcmp(argv[1], "warm");
    if (cache_state("dso", argv[2], warm) || cache_state("input", argv[5], warm)) return 2;
    fflush(stdout);
    /* Give the measured decoder fresh rusage, excluding file-cache preparation. */
    pid_t child = fork();
    if (child < 0) return 2;
    if (child > 0) {
        int status;
        if (waitpid(child, &status, 0) != child || !WIFEXITED(status)) return 2;
        return WEXITSTATUS(status);
    }
    struct timespec moment;
    if (setenv("LD_LIBRARY_PATH", argv[3], 1) || clock_gettime(CLOCK_MONOTONIC, &moment)) return 2;
    char value[32];
    snprintf(value, sizeof(value), "%llu",
             (unsigned long long)moment.tv_sec * 1000000000 + moment.tv_nsec);
    if (setenv("BENCH_EXEC_NS", value, 1)) return 2;
    /* Tizen can sanitize LD_LIBRARY_PATH at a security-domain transition. */
    char *run[argc];
    run[0] = "/lib/ld-linux.so.3";
    run[1] = "--library-path";
    run[2] = argv[3];
    for (int i = 4; i <= argc; ++i) run[i-1] = argv[i];
    execv(run[0], run);
    perror("exec");
    return 2;
}
