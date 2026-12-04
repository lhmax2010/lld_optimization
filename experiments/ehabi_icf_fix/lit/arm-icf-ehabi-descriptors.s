# REQUIRES: arm
# RUN: llvm-mc -filetype=obj -triple=armv7a-none-linux-gnueabi %s -o %t.o
# RUN: ld.lld -shared --icf=safe --no-merge-exidx-entries --print-icf-sections %t.o -o %t.so 2>&1 | FileCheck %s --check-prefix=FOLD
# RUN: llvm-readelf --unwind %t.so | FileCheck %s --check-prefix=EHABI
# RUN: ld.lld -shared --icf=all --no-merge-exidx-entries --print-icf-sections %t.o -o %t.all.so 2>&1 | FileCheck %s --check-prefix=FOLD
# RUN: llvm-readelf --unwind %t.all.so | FileCheck %s --check-prefix=EHABI

# Equal CANTUNWIND and equal inline descriptors may still fold.
# FOLD-DAG: removing identical section {{.*}}:(.text.cant_b)
# FOLD-DAG: removing identical section {{.*}}:(.text.inline_b)
# An extab entry carries a personality/handler/LSDA and remains unique;
# the EHABI checks below require both names to retain entries.

# CANTUNWIND and inline-unwind code must keep different records.
# EHABI: FunctionName: cant_a
# EHABI: Model: CantUnwind
# EHABI: FunctionName: inline_a
# EHABI: Model: Compact (Inline)
# EHABI: FunctionName: different
# EHABI: Model: Compact (Inline)
# EHABI: FunctionName: extab_a
# EHABI: Model: Generic
# EHABI: FunctionName: extab_b
# EHABI: Model: Generic

.syntax unified
.arm

.macro function name, unwind
  .section .text.\name,"ax",%progbits
  .global \name
  .hidden \name
  .type \name,%function
\name:
  .fnstart
  .if \unwind
    .save {lr}
  .else
    .cantunwind
  .endif
  push {lr}
  pop {pc}
  .fnend
  .size \name, .-\name
.endm

function cant_a, 0
function cant_b, 0
function inline_a, 1
function inline_b, 1

# Same instructions but a different inline unwind descriptor.
.section .text.different,"ax",%progbits
.global different
.hidden different
.type different,%function
different:
  .fnstart
  .save {r4, lr}
  push {lr}
  pop {pc}
  .fnend
.size different, .-different

.section .text.extab_a,"ax",%progbits
.global extab_a
.hidden extab_a
.type extab_a,%function
extab_a:
  .fnstart
  bx lr
  .personality __gxx_personality_v0
  .handlerdata
  .long 1
  .section .text.extab_a
  .fnend
.size extab_a, .-extab_a

.section .text.extab_b,"ax",%progbits
.global extab_b
.hidden extab_b
.type extab_b,%function
extab_b:
  .fnstart
  bx lr
  .personality __gxx_personality_v0
  .handlerdata
  .long 2
  .section .text.extab_b
  .fnend
.size extab_b, .-extab_b

.section .text.personality,"ax",%progbits
.global __gxx_personality_v0
.hidden __gxx_personality_v0
.type __gxx_personality_v0,%function
__gxx_personality_v0:
  bx lr

.addrsig
