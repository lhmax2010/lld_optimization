	.syntax	unified
	.eabi_attribute	67, "2.09"	@ Tag_conformance
	.eabi_attribute	6, 10	@ Tag_CPU_arch
	.eabi_attribute	7, 65	@ Tag_CPU_arch_profile
	.eabi_attribute	8, 1	@ Tag_ARM_ISA_use
	.eabi_attribute	9, 2	@ Tag_THUMB_ISA_use
	.fpu	neon
	.eabi_attribute	34, 1	@ Tag_CPU_unaligned_access
	.eabi_attribute	15, 1	@ Tag_ABI_PCS_RW_data
	.eabi_attribute	16, 1	@ Tag_ABI_PCS_RO_data
	.eabi_attribute	17, 2	@ Tag_ABI_PCS_GOT_use
	.eabi_attribute	20, 1	@ Tag_ABI_FP_denormal
	.eabi_attribute	21, 0	@ Tag_ABI_FP_exceptions
	.eabi_attribute	23, 3	@ Tag_ABI_FP_number_model
	.eabi_attribute	24, 1	@ Tag_ABI_align_needed
	.eabi_attribute	25, 1	@ Tag_ABI_align_preserved
	.eabi_attribute	38, 1	@ Tag_ABI_FP_16bit_format
	.eabi_attribute	18, 4	@ Tag_ABI_PCS_wchar_t
	.eabi_attribute	26, 2	@ Tag_ABI_enum_size
	.eabi_attribute	14, 0	@ Tag_ABI_PCS_R9_use
	.file	"tune_sample.c"
	.text
	.globl	sum_bytes                       @ -- Begin function sum_bytes
	.p2align	1
	.type	sum_bytes,%function
	.code	16
	.thumb_func
sum_bytes:                              @ @sum_bytes
	.fnstart
@ %bb.0:
	cbz	r1, .LBB0_4
@ %bb.1:
	mov	r2, r0
	movs	r0, #0
.LBB0_2:                                @ =>This Inner Loop Header: Depth=1
	ldrb	r3, [r2], #1
	subs	r1, #1
	add	r0, r3
	bne	.LBB0_2
@ %bb.3:
	bx	lr
.LBB0_4:
	movs	r0, #0
	bx	lr
.Lfunc_end0:
	.size	sum_bytes, .Lfunc_end0-sum_bytes
	.cantunwind
	.fnend
                                        @ -- End function
	.globl	find_tag                        @ -- Begin function find_tag
	.p2align	1
	.type	find_tag,%function
	.code	16
	.thumb_func
find_tag:                               @ @find_tag
	.fnstart
@ %bb.0:
	cbz	r1, .LBB1_4
@ %bb.1:
	mov	r12, r0
	movs	r0, #0
.LBB1_2:                                @ =>This Inner Loop Header: Depth=1
	ldrb.w	r3, [r12, r0]
	adds	r0, #1
	cmp	r3, r2
	it	eq
	bxeq	lr
.LBB1_3:                                @   in Loop: Header=BB1_2 Depth=1
	cmp	r1, r0
	bne	.LBB1_2
.LBB1_4:
	movs	r0, #0
	bx	lr
.Lfunc_end1:
	.size	find_tag, .Lfunc_end1-find_tag
	.cantunwind
	.fnend
                                        @ -- End function
	.globl	blend                           @ -- Begin function blend
	.p2align	1
	.type	blend,%function
	.code	16
	.thumb_func
blend:                                  @ @blend
	.fnstart
@ %bb.0:
	cbz	r2, .LBB2_4
@ %bb.1:
	.save	{r7, lr}
	push	{r7, lr}
.LBB2_2:                                @ =>This Inner Loop Header: Depth=1
	ldrb.w	r12, [r0]
	subs	r2, #1
	ldrb	lr, [r1], #1
	add.w	r3, r12, r12, lsl #1
	add	r3, lr
	lsr.w	r3, r3, #2
	strb	r3, [r0], #1
	bne	.LBB2_2
@ %bb.3:
	pop.w	{r7, lr}
.LBB2_4:
	bx	lr
.Lfunc_end2:
	.size	blend, .Lfunc_end2-blend
	.cantunwind
	.fnend
                                        @ -- End function
	.ident	"clang version 22.1.8"
	.section	".note.GNU-stack","",%progbits
	.addrsig
	.eabi_attribute	30, 3	@ Tag_ABI_optimization_goals
