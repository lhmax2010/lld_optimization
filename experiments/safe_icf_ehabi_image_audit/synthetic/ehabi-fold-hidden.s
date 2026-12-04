.syntax unified
.thumb

// Two byte-identical functions with different ARM EHABI contracts.
// The first definition is intentionally CANTUNWIND so ICF can select it.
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

// The unresolved callee keeps the relocation identical in both functions.
// A real callee that throws must be able to unwind through good.
.addrsig
