.syntax unified
.cpu cortex-a9
.eabi_attribute 6, 10
.eabi_attribute 7, 65
.eabi_attribute 9, 2
.thumb

.macro thumb_start name
.section .text.\name,"ax",%progbits
.p2align 1
.globl \name
.type \name,%function
.thumb_func
\name:
.endm

thumb_start pin_left
  movs r0, #11
  bx lr
.size pin_left, .-pin_left

thumb_start range_src
.fnstart
  b.w range_dst
.cantunwind
.fnend
.size range_src, .-range_src

thumb_start gap_pad
  .space 0x1001000, 0
.size gap_pad, .-gap_pad

thumb_start range_dst
  movs r0, #12
  bx lr
.size range_dst, .-range_dst

thumb_start pin_right
  movs r0, #13
  bx lr
.size pin_right, .-pin_right

thumb_start thumb_jump
  b.w arm_target
.size thumb_jump, .-thumb_jump

.arm
.section .text.arm_target,"ax",%progbits
.p2align 2
.globl arm_target
.type arm_target,%function
arm_target:
  bx lr
.size arm_target, .-arm_target

.cg_profile range_src, range_dst, 65536
