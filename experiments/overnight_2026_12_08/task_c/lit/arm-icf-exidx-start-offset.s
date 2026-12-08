# REQUIRES: arm
# RUN: llvm-mc -filetype=obj -triple=armv7a-none-linux-gnueabi %s -o %t.o
# RUN: { echo BEGIN; ld.lld -shared --icf=safe --no-merge-exidx-entries --print-icf-sections %t.o -o %t.safe.so; echo END; } 2>&1 | FileCheck %s --check-prefix=NOFOLD
# RUN: { echo BEGIN; ld.lld -shared --icf=all --no-merge-exidx-entries --print-icf-sections %t.o -o %t.all.so; echo END; } 2>&1 | FileCheck %s --check-prefix=NOFOLD
# NOFOLD: BEGIN
# NOFOLD-NOT: removing identical section
# NOFOLD: END

# These sections have identical code and CANTUNWIND words. Their exidx
# PREL31 implicit addends differ: 4 versus 0. The unwind ranges differ.
.syntax unified
.arm
.section .text.offset_a,"ax",%progbits
.global offset_a
.hidden offset_a
.type offset_a,%function
  nop
  .fnstart
offset_a:
  bx lr
  .cantunwind
  .fnend
.section .text.offset_b,"ax",%progbits
.global offset_b
.hidden offset_b
.type offset_b,%function
  .fnstart
  nop
offset_b:
  bx lr
  .cantunwind
  .fnend
.addrsig
