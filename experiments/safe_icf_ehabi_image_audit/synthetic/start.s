.syntax unified
.thumb
.global _start
.type _start,%function
.thumb_func
_start:
  bl main
  mov r7, #1
  svc #0
