# REQUIRES: x86
# RUN: llvm-mc -filetype=obj -triple=x86_64-unknown-linux-gnu %s -o %t.o
# RUN: ld.lld -shared --icf=safe --print-icf-sections %t.o -o %t.so 2>&1 | FileCheck %s

# CHECK: removing identical section {{.*}}:(.text.second)

.section .text.first,"ax",@progbits
.globl first
.hidden first
.type first,@function
first:
  ret

.section .text.second,"ax",@progbits
.globl second
.hidden second
.type second,@function
second:
  ret

.addrsig
