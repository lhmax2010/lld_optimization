	.syntax	unified
	.eabi_attribute	67, "2.09"	@ Tag_conformance
	.cpu	cortex-a9
	.eabi_attribute	6, 10	@ Tag_CPU_arch
	.eabi_attribute	7, 65	@ Tag_CPU_arch_profile
	.eabi_attribute	8, 1	@ Tag_ARM_ISA_use
	.eabi_attribute	9, 2	@ Tag_THUMB_ISA_use
	.fpu	neon-fp16
	.eabi_attribute	36, 1	@ Tag_FP_HP_extension
	.eabi_attribute	42, 1	@ Tag_MPextension_use
	.eabi_attribute	34, 1	@ Tag_CPU_unaligned_access
	.eabi_attribute	68, 1	@ Tag_Virtualization_use
	.eabi_attribute	17, 1	@ Tag_ABI_PCS_GOT_use
	.eabi_attribute	20, 1	@ Tag_ABI_FP_denormal
	.eabi_attribute	21, 1	@ Tag_ABI_FP_exceptions
	.eabi_attribute	23, 3	@ Tag_ABI_FP_number_model
	.eabi_attribute	24, 1	@ Tag_ABI_align_needed
	.eabi_attribute	25, 1	@ Tag_ABI_align_preserved
	.eabi_attribute	38, 1	@ Tag_ABI_FP_16bit_format
	.eabi_attribute	14, 0	@ Tag_ABI_PCS_R9_use
	.file	"divide.ll"
	.text
	.globl	unsigned_divide                 @ -- Begin function unsigned_divide
	.p2align	1
	.type	unsigned_divide,%function
	.code	16
	.thumb_func
unsigned_divide:                        @ @unsigned_divide
	.fnstart
@ %bb.0:                                @ %entry
	udiv	r0, r0, r1
	bx	lr
.Lfunc_end0:
	.size	unsigned_divide, .Lfunc_end0-unsigned_divide
	.fnend
                                        @ -- End function
	.globl	signed_divide                   @ -- Begin function signed_divide
	.p2align	1
	.type	signed_divide,%function
	.code	16
	.thumb_func
signed_divide:                          @ @signed_divide
	.fnstart
@ %bb.0:                                @ %entry
	sdiv	r0, r0, r1
	bx	lr
.Lfunc_end1:
	.size	signed_divide, .Lfunc_end1-signed_divide
	.fnend
                                        @ -- End function
	.section	".note.GNU-stack","",%progbits
	.eabi_attribute	30, 1	@ Tag_ABI_optimization_goals
