ENTRY(pin_left)
SECTIONS {
  . = 0x10000;
  .text : {
    *(.text.pin_left .text.cold_gap .text.hot_from)
    *(.text.pin_right .text.hot_to .text.icf_left .text.icf_right)
  }
  .separate_exec : { *(.separate_exec) }
}
