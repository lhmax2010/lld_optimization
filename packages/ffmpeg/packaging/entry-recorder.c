#define _GNU_SOURCE
#include <elf.h>
#include <link.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define NI __attribute__((no_instrument_function))
#define CAP 8192u
#define SLOTS 32768u
#define ALOAD(p) __atomic_load_n(p, __ATOMIC_SEQ_CST)
#define ASTORE(p, v) __atomic_store_n(p, v, __ATOMIC_SEQ_CST)

struct event { uintptr_t address; unsigned phase; };
static struct event events[CAP];
static uintptr_t seen[SLOTS];
static unsigned count, dropped, writing, phase, stopped;
static uintptr_t bias;
static unsigned char build_id[64];
static unsigned build_id_size;
static const ElfW(Phdr) *headers;
static unsigned header_count;
void av_orderfile_first_frame_marker(void);
void __cyg_profile_func_enter_bare(void);

NI void av_orderfile_first_frame_marker(void)
{
    ASTORE(&phase, 1);
}

NI void __cyg_profile_func_enter_bare(void)
{
    if (ALOAD(&stopped))
        return;
    __atomic_add_fetch(&writing, 1, __ATOMIC_SEQ_CST);
    if (ALOAD(&stopped))
        goto done;
    uintptr_t pc = (uintptr_t)__builtin_return_address(0);
    uintptr_t key = pc & ~(uintptr_t)1;
    if (!key) {
        __atomic_add_fetch(&dropped, 1, __ATOMIC_RELAXED);
        goto done;
    }
    unsigned slot = (unsigned)((key >> 1) * 2654435761u) & (SLOTS - 1);
    for (unsigned n = 0; n < SLOTS; ++n, slot = (slot + 1) & (SLOTS - 1)) {
        uintptr_t prior = ALOAD(&seen[slot]);
        if (prior == key)
            goto done;
        if (!prior && __atomic_compare_exchange_n(&seen[slot], &prior, key, 0,
                                                   __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST)) {
            unsigned i = __atomic_fetch_add(&count, 1, __ATOMIC_SEQ_CST);
            if (i < CAP)
                events[i] = (struct event){pc, ALOAD(&phase)};
            else
                __atomic_add_fetch(&dropped, 1, __ATOMIC_RELAXED);
            goto done;
        }
        if (prior == key)
            goto done;
    }
    __atomic_add_fetch(&dropped, 1, __ATOMIC_RELAXED);
done:
    __atomic_sub_fetch(&writing, 1, __ATOMIC_SEQ_CST);
}

static NI int locate(struct dl_phdr_info *info, size_t unused, void *opaque)
{
    (void)unused;
    uintptr_t self = *(uintptr_t *)opaque;
    int owns = 0;
    for (unsigned i = 0; i < info->dlpi_phnum; ++i) {
        const ElfW(Phdr) *p = &info->dlpi_phdr[i];
        uintptr_t begin = info->dlpi_addr + p->p_vaddr;
        if (p->p_type == PT_LOAD && p->p_flags & PF_X &&
            self >= begin && self - begin < p->p_memsz)
            owns = 1;
    }
    if (!owns)
        return 0;
    bias = info->dlpi_addr;
    headers = info->dlpi_phdr;
    header_count = info->dlpi_phnum;
    for (unsigned i = 0; i < header_count; ++i) {
        const ElfW(Phdr) *p = &headers[i];
        if (p->p_type != PT_NOTE)
            continue;
        const unsigned char *cursor = (const unsigned char *)(bias + p->p_vaddr);
        size_t remaining = p->p_filesz;
        while (remaining >= sizeof(ElfW(Nhdr))) {
            ElfW(Nhdr) note;
            memcpy(&note, cursor, sizeof(note));
            cursor += sizeof(note);
            remaining -= sizeof(note);
            if (note.n_namesz > remaining || note.n_descsz > remaining)
                break;
            size_t names = ((size_t)note.n_namesz + 3) & ~(size_t)3;
            size_t desc = ((size_t)note.n_descsz + 3) & ~(size_t)3;
            if (names > remaining || desc > remaining - names)
                break;
            if (note.n_type == NT_GNU_BUILD_ID && note.n_namesz == 4 &&
                !memcmp(cursor, "GNU", 4) && note.n_descsz <= sizeof(build_id)) {
                build_id_size = note.n_descsz;
                memcpy(build_id, cursor + names, build_id_size);
                return 1;
            }
            cursor += names + desc;
            remaining -= names + desc;
        }
    }
    return 1;
}

static NI int executable_offset(uintptr_t offset)
{
    for (unsigned i = 0; i < header_count; ++i) {
        const ElfW(Phdr) *p = &headers[i];
        if (p->p_type == PT_LOAD && p->p_flags & PF_X &&
            offset >= p->p_vaddr && offset - p->p_vaddr < p->p_filesz)
            return 1;
    }
    return 0;
}

static NI __attribute__((destructor)) void write_profile(void)
{
    const char *path = getenv("ORDERFILE_ENTRY_PATH");
    if (!path)
        return;
    ASTORE(&stopped, 1);
    while (ALOAD(&writing))
        ;
    uintptr_t self = (uintptr_t)&__cyg_profile_func_enter_bare & ~(uintptr_t)1;
    dl_iterate_phdr(locate, &self);
    unsigned n = ALOAD(&count);
    FILE *stream = fopen(path, "wx");
    if (!stream)
        return;
    fprintf(stream, "ENTRYv1 %d %lx %u %u %u ", (int)getpid(),
            (unsigned long)bias, n, ALOAD(&dropped), ALOAD(&phase));
    for (unsigned i = 0; i < build_id_size; ++i)
        fprintf(stream, "%02x", build_id[i]);
    fputc('\n', stream);
    unsigned invalid = 0;
    for (unsigned i = 0; i < n && i < CAP; ++i) {
        uintptr_t pc = events[i].address;
        uintptr_t normalized = pc & ~(uintptr_t)1;
        if (normalized < bias || !executable_offset(normalized - bias))
            ++invalid;
        fprintf(stream, "%u %u %lx %lx\n", i, events[i].phase,
                (unsigned long)pc, (unsigned long)(normalized - bias));
    }
    fprintf(stream, "END %u\n", invalid);
    fclose(stream);
}
