#include "v0-base.h"
struct Derived final : Base {
  int value() const override;
};
int Derived::value() const { return 40; }
extern "C" __attribute__((noreturn)) void _start() {
  Derived item;
  register int r0 __asm__("r0") = dispatch(item) == 42 ? 0 : 1;
  register int r7 __asm__("r7") = 1; // Linux ARM EABI exit.
  __asm__ volatile("svc 0" : : "r"(r0), "r"(r7) : "memory");
  __builtin_unreachable();
}
