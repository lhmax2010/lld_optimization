# Proposed regression for lld/test/ELF, to land with an ARM EHABI ICF fix.
# RUN: llvm-mc -filetype=obj -triple=thumbv7-unknown-linux-gnueabi %s -o %t.o
# RUN: %ld.lld -m armelf_linux_eabi -shared --icf=safe -o %t.so %t.o
# RUN: llvm-readelf --unwind %t.so | FileCheck %s
# CHECK: <bad>: 0x1 [cantunwind]
# CHECK: <good>: 0x808400b0

.syntax unified
.thumb
.section .text.bad,"ax",%progbits
.global bad
.hidden bad
.type bad,%function
.thumb_func
bad:
  .fnstart
  .cantunwind
  push {lr}
  bl callee
  pop {pc}
  .fnend
.size bad, .-bad

.section .text.good,"ax",%progbits
.global good
.hidden good
.type good,%function
.thumb_func
good:
  .fnstart
  .save {lr}
  push {lr}
  bl callee
  pop {pc}
  .fnend
.size good, .-good

.addrsig
