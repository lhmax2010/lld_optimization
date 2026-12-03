.syntax unified
.cpu cortex-a9
.eabi_attribute 6, 10
.eabi_attribute 7, 65
.eabi_attribute 9, 2
.thumb

.macro body name, value
.type \name,%function
.thumb_func
\name:
  movs r0, #\value
  bx lr
.size \name, .-\name
.endm

.macro unit name, value
.section .text.\name,"ax",%progbits
.p2align 1
.globl \name
body \name, \value
.endm

unit boot_a, 1

.section .text.res_from,"ax",%progbits
.p2align 1
.globl res_from
.type res_from,%function
.thumb_func
res_from:
  b.w res_to
.size res_from, .-res_from

.section .text.gap_blob,"ax",%progbits
.p2align 1
.globl gap_blob
.type gap_blob,%function
.thumb_func
gap_blob:
  .space 0x11000, 0
.size gap_blob, .-gap_blob

unit boot_b, 2

.section .text.pair_head,"ax",%progbits
.p2align 1
.globl pair_head
body pair_head, 3
body pair_tail, 4

unit boot_leaf.llvm.42, 5
unit res_to, 6
unit tail_end, 7

.cg_profile res_from, res_to, 4096
