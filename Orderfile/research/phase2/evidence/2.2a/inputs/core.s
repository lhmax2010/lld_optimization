.syntax unified
.cpu cortex-a9
.eabi_attribute 6, 10
.eabi_attribute 7, 65
.eabi_attribute 9, 2
.thumb

.macro thumb_body name, value, section
.section \section,"ax",%progbits
.p2align 1
.globl \name
.type \name,%function
.thumb_func
\name:
  movs r0, #\value
  bx lr
.size \name, .-\name
.endm

thumb_body pin_left, 1, .text.pin_left
thumb_body hot_from, 2, .text.hot_from
thumb_body cold_gap, 3, .text.cold_gap
thumb_body hot_to, 4, .text.hot_to
thumb_body pin_right, 5, .text.pin_right
thumb_body icf_left, 77, .text.icf_left
thumb_body icf_right, 77, .text.icf_right
thumb_body dead_code, 90, .text.dead_code
thumb_body side_code, 91, .separate_exec

.ifdef WITH_GRAPH
.cg_profile hot_from, hot_to, 1024
.cg_profile hot_from, hot_to, 256
.cg_profile hot_to, hot_to, 7
.cg_profile cold_gap, hot_from, 0
.cg_profile hot_from, side_code, 3
.cg_profile hot_from, dead_code, 5
.cg_profile icf_left, icf_right, 9
.endif
