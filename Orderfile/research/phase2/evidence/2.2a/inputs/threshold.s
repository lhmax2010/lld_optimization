.syntax unified
.cpu cortex-a9
.eabi_attribute 6, 10
.eabi_attribute 7, 65
.eabi_attribute 9, 2

.macro payload name, size
.ifdef NON_EXEC
.section .rodata.\name,"a",%progbits
.else
.section .text.\name,"ax",%progbits
.endif
.globl \name
\name:
.zero \size
.size \name, .-\name
.endm

payload before_marker, 4
payload bulk_marker, PAD_BYTES
payload after_marker, 4
payload ordered_marker, 4
