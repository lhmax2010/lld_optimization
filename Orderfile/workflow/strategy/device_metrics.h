/* Timing and optional smaps hooks for the frozen Phase 3 decoder oracle. */
#include <stdint.h>
#include <link.h>
#include <errno.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <time.h>

static uint64_t exec_ns, init_ns, initialized_ns, first_ns, last_ns;
static long code_rss = -1, code_pss = -1, proc_rss = -1, proc_pss = -1;
static const char *mapped_codec;
static int sample_memory;

static uint64_t now_ns(void)
{
    struct timespec clock;
    if (clock_gettime(CLOCK_MONOTONIC, &clock)) exit(2);
    return (uint64_t)clock.tv_sec * 1000000000 + clock.tv_nsec;
}

static void usage_memory(void)
{
    struct stat mapped;
    if (stat(mapped_codec, &mapped)) {
        printf("memory_probe=stat:%d\n", errno);
        return;
    }
    FILE *maps = fopen("/proc/self/smaps", "r");
    if (!maps) {
        printf("memory_probe=smaps:%d\n", errno);
        return;
    }
    char line[1024], perms[5];
    size_t matches = 0;
    long r = 0, p = 0, all_r = 0, all_p = 0, kb;
    int executable = 0, fields = 0;
    while (fgets(line, sizeof(line), maps)) {
        unsigned long start, stop;
        unsigned int major_id, minor_id;
        unsigned long long ino;
        if (sscanf(line, "%lx-%lx %4s %*x %x:%x %llu",
                   &start, &stop, perms, &major_id, &minor_id, &ino) == 6) {
            executable = !strcmp(perms, "r-xp") && ino == mapped.st_ino &&
                         major_id == major(mapped.st_dev) && minor_id == minor(mapped.st_dev);
            matches += executable;
        } else if (sscanf(line, "Rss: %ld kB", &kb) == 1) {
            all_r += kb;
            if (executable) r += kb;
        } else if (sscanf(line, "Pss: %ld kB", &kb) == 1) {
            all_p += kb;
            if (executable) p += kb;
            ++fields;
        }
    }
    fclose(maps);
    printf("memory_probe=rx_vmas:%zu,pss_fields:%d\n", matches, fields);
    if (matches && fields) {
        code_rss = r;
        code_pss = p;
        proc_rss = all_r;
        proc_pss = all_p;
    }
}

static int loaded_build_id(struct dl_phdr_info *info, size_t size, void *data)
{
    (void)size;
    (void)data;
    if (strcmp(info->dlpi_name, mapped_codec)) return 0;
    for (int i = 0; i < info->dlpi_phnum; ++i) {
        const ElfW(Phdr) *p = &info->dlpi_phdr[i];
        if (p->p_type != PT_NOTE) continue;
        const unsigned char *note = (void *)(info->dlpi_addr + p->p_vaddr);
        const unsigned char *end = note + p->p_memsz;
        while ((size_t)(end - note) >= sizeof(ElfW(Nhdr))) {
            ElfW(Nhdr) head;
            memcpy(&head, note, sizeof(head));
            note += sizeof(head);
            size_t name_bytes = (head.n_namesz + 3u) & ~3u;
            size_t desc_bytes = (head.n_descsz + 3u) & ~3u;
            if (name_bytes + desc_bytes > (size_t)(end - note)) break;
            if (head.n_type == NT_GNU_BUILD_ID && head.n_namesz == 4 && !memcmp(note, "GNU", 4)) {
                printf("loaded_build_id=");
                for (unsigned j = 0; j < head.n_descsz; ++j) printf("%02x", note[name_bytes + j]);
                puts("");
                return 1;
            }
            note += name_bytes + desc_bytes;
        }
    }
    return 0;
}

static void bench_finish(int frames)
{
    struct rusage stats;
    if (!exec_ns || exec_ns > init_ns || initialized_ns < init_ns ||
        first_ns < initialized_ns || last_ns < first_ns || getrusage(RUSAGE_SELF, &stats)) exit(2);
    const uint64_t user_us = (uint64_t)stats.ru_utime.tv_sec * 1000000 + stats.ru_utime.tv_usec;
    const uint64_t system_us = (uint64_t)stats.ru_stime.tv_sec * 1000000 + stats.ru_stime.tv_usec;
    if (dl_iterate_phdr(loaded_build_id, NULL) != 1) exit(2);
    printf("metrics process_first_ns=%llu decoder_init_ns=%llu decoder_first_ns=%llu "
           "wall_ns=%llu steady_ns=%llu frames=%d user_us=%llu system_us=%llu "
           "minor_faults=%ld major_faults=%ld voluntary_cs=%ld involuntary_cs=%ld "
           "code_rss_kib=%ld code_pss_kib=%ld process_rss_kib=%ld process_pss_kib=%ld\n",
           (unsigned long long)(first_ns - exec_ns), (unsigned long long)(initialized_ns - init_ns),
           (unsigned long long)(first_ns - initialized_ns), (unsigned long long)(last_ns - exec_ns),
           (unsigned long long)(last_ns - first_ns), frames, (unsigned long long)user_us,
           (unsigned long long)system_us, stats.ru_minflt, stats.ru_majflt, stats.ru_nvcsw, stats.ru_nivcsw,
           code_rss, code_pss, proc_rss, proc_pss);
}
