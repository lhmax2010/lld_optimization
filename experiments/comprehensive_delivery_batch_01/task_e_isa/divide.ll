target triple = "thumbv7-unknown-linux-gnueabi"

define i32 @unsigned_divide(i32 %a, i32 %b) {
entry:
  %r = udiv i32 %a, %b
  ret i32 %r
}

define i32 @signed_divide(i32 %a, i32 %b) {
entry:
  %r = sdiv i32 %a, %b
  ret i32 %r
}
