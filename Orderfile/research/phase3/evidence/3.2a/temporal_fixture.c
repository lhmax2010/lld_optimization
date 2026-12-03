#include <stdio.h>

static volatile unsigned state;

__attribute__((noinline))
void phase3_a(void)
{
    state = state * 10 + 1;
}

__attribute__((noinline))
void phase3_b(void)
{
    state = state * 10 + 2;
}

__attribute__((noinline, used))
void phase3_never(void)
{
    state = state * 10 + 3;
}

int main(int argc, char **argv)
{
    if (argc != 2 || argv[1][0] == '\0' || argv[1][1] != '\0')
        return 2;

    const char mode = argv[1][0];
    unsigned expected;
    if (mode == 'A') {
        phase3_a();
        phase3_b();
        phase3_a();
        expected = 121;
    } else if (mode == 'B') {
        phase3_b();
        phase3_a();
        phase3_b();
        expected = 212;
    } else {
        return 2;
    }

    printf("%c:%u\n", mode, state);
    return state == expected ? 0 : 1;
}
