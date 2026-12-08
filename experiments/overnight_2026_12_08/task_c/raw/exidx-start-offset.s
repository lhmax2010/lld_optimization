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
