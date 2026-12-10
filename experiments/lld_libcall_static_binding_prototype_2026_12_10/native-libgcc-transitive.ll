; REQUIRES: arm
; Native ARM libgcc.a members may refer to other members after LTO creates
; the first runtime call. Keep both definitions lazy until referenced.
; RUN: rm -rf %t && split-file %s %t && cd %t
; RUN: llvm-as main.ll -o main.bc
; RUN: llvm-mc -filetype=obj -triple=armv7-none-unknown-eabi helper.s -o helper.o
; RUN: llvm-mc -filetype=obj -triple=armv7-none-unknown-eabi dependency.s -o dependency.o
; RUN: llvm-mc -filetype=obj -triple=armv7-none-unknown-eabi manual.s -o manual.o
; RUN: llvm-mc -filetype=obj -triple=armv7-none-unknown-eabi shared.s -o shared.o
; RUN: llvm-mc -filetype=obj -triple=armv7-none-unknown-eabi native-main.s -o native-main.o
; RUN: llvm-ar crs libgcc.a helper.o dependency.o
; RUN: llvm-ar crs libother.a manual.o
; RUN: ld.lld -shared shared.o -soname libshared.so -o libshared.so

; RUN: ld.lld -shared main.bc libgcc.a libother.a libshared.so --why-extract=before.why -o before.so
; RUN: FileCheck %s --check-prefix=EXTRACT < before.why
; RUN: llvm-nm before.so | FileCheck %s --check-prefix=STATIC
; EXTRACT-DAG: libgcc.a(helper.o) __aeabi_ldivmod
; EXTRACT-DAG: libgcc.a(dependency.o) __udivmoddi4
; STATIC-DAG: T __aeabi_ldivmod
; STATIC-DAG: T __udivmoddi4

; DSO before archive and a separate non-runtime archive preserve the same
; runtime priority and ordinary shared precedence for manual_symbol.
; RUN: ld.lld -shared main.bc libshared.so libother.a libgcc.a --why-extract=after.why -o after.so
; RUN: FileCheck %s --check-prefix=EXTRACT < after.why
; RUN: llvm-readelf --dyn-syms after.so | FileCheck %s --check-prefix=MANUAL
; MANUAL: UND manual_symbol

; Without bitcode, the DSO wins even over a native archive named libgcc.a.
; RUN: ld.lld -shared native-main.o libshared.so libgcc.a libother.a -o no-lto.so
; RUN: llvm-readelf --dyn-syms no-lto.so | FileCheck %s --check-prefix=NO-LTO
; NO-LTO-DAG: UND __aeabi_ldivmod
; NO-LTO-DAG: UND manual_symbol

;--- main.ll
target datalayout = "e-m:e-p:32:32-Fi8-i64:64-v128:64:128-a:0:32-n32-S64"
target triple = "armv7-none-unknown-eabi"
declare i32 @manual_symbol()
define i64 @compute(i64 %num, i64 %denom) {
entry:
  %quot = sdiv i64 %num, %denom
  %manual = call i32 @manual_symbol()
  %extended = zext i32 %manual to i64
  %sum = add i64 %quot, %extended
  ret i64 %sum
}

;--- helper.s
.syntax unified
.text
.globl __aeabi_ldivmod
.type __aeabi_ldivmod,%function
__aeabi_ldivmod:
  push {lr}
  bl __udivmoddi4
  pop {pc}
.size __aeabi_ldivmod, . - __aeabi_ldivmod

;--- dependency.s
.syntax unified
.text
.globl __udivmoddi4
.type __udivmoddi4,%function
__udivmoddi4:
  bx lr
.size __udivmoddi4, . - __udivmoddi4

;--- manual.s
.syntax unified
.text
.globl manual_symbol
.type manual_symbol,%function
manual_symbol:
  mov r0, #1
  bx lr
.size manual_symbol, . - manual_symbol

;--- shared.s
.syntax unified
.text
.globl __aeabi_ldivmod
.type __aeabi_ldivmod,%function
__aeabi_ldivmod:
  bx lr
.size __aeabi_ldivmod, . - __aeabi_ldivmod
.globl __udivmoddi4
.type __udivmoddi4,%function
__udivmoddi4:
  bx lr
.size __udivmoddi4, . - __udivmoddi4
.globl manual_symbol
.type manual_symbol,%function
manual_symbol:
  mov r0, #1
  bx lr
.size manual_symbol, . - manual_symbol

;--- native-main.s
.syntax unified
.text
.globl native_entry
.type native_entry,%function
native_entry:
  push {lr}
  bl __aeabi_ldivmod
  bl manual_symbol
  pop {pc}
.size native_entry, . - native_entry
