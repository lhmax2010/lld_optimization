# REQUIRES: arm
# RUN: llvm-mc -filetype=obj -triple=armv7a-none-linux-gnueabi %s -o %t.o
# RUN: %python %S/Inputs/arm-icf-ehabi-negative-mutate.py %t.o %t.mut.o
# RUN: ld.lld -shared --icf=safe --no-merge-exidx-entries %t.mut.o -o %t.safe.so
# RUN: %python %S/Inputs/arm-icf-ehabi-negative-check.py %t.safe.so
# RUN: llvm-readelf --unwind %t.safe.so | FileCheck %s --check-prefix=KEEP
# RUN: ld.lld -shared --icf=all --no-merge-exidx-entries %t.mut.o -o %t.all.so
# RUN: %python %S/Inputs/arm-icf-ehabi-negative-check.py %t.all.so
# RUN: llvm-readelf --unwind %t.all.so | FileCheck %s --check-prefix=KEEP

# KEEP: FunctionName: type_a
# KEEP: FunctionName: type_b
# KEEP: FunctionName: personality_a
# KEEP: FunctionName: personality_b
# KEEP: FunctionName: lsda_a
# KEEP: FunctionName: lsda_b
# KEEP: FunctionName: offset_a
# KEEP: FunctionName: offset_b
# KEEP: FunctionName: rela_a
# KEEP: FunctionName: rela_b

.syntax unified
.arm

.macro FUN name, imm, pers, payload
  .section .text.\name,"ax",%progbits
  .global \name
  .hidden \name
  .type \name,%function
\name:
  .fnstart
  mov r0, #\imm
  bx lr
  .personality \pers
  .handlerdata
  .word \payload
  .section .text.\name
  .fnend
  .size \name, .-\name
.endm

# Equal raw extab bytes but different R_ARM_TARGET2 typeinfo targets.
FUN type_a, 1, personality_main, _ZTIa(TARGET2)
FUN type_b, 1, personality_main, _ZTIb(TARGET2)

# Equal payload bytes but different personality relocation targets.
FUN personality_a, 2, personality_one, 1
FUN personality_b, 2, personality_two, 1

# Same personality but different LSDA payload bytes.
FUN lsda_a, 3, personality_main, 11
FUN lsda_b, 3, personality_main, 12

# Mutation: the second exidx descriptor has a nonzero implicit addend.
FUN offset_a, 4, personality_main, 1
FUN offset_b, 4, personality_main, 1

# Mutation: the second exidx relocation section is SHT_RELA.
FUN rela_a, 5, personality_main, 1
FUN rela_b, 5, personality_main, 1

.section .text.personality_main,"ax",%progbits
.global personality_main
.hidden personality_main
.type personality_main,%function
personality_main:
  mov r0, #10
  bx lr

.section .text.personality_one,"ax",%progbits
.global personality_one
.hidden personality_one
.type personality_one,%function
personality_one:
  mov r0, #11
  bx lr

.section .text.personality_two,"ax",%progbits
.global personality_two
.hidden personality_two
.type personality_two,%function
personality_two:
  mov r0, #12
  bx lr

.section .rodata.typeinfo,"a",%progbits
.global _ZTIa
.hidden _ZTIa
_ZTIa: .word 1
.global _ZTIb
.hidden _ZTIb
_ZTIb: .word 2

.addrsig
