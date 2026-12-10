#!/usr/bin/env python3
"""Small ELF32 RELR regression cases for the read-only census parser."""
from census import decode_relr, page_set


def words(*values):
    return b''.join(x.to_bytes(4, 'little') for x in values)


assert list(decode_relr(words(0x1000, 0b1011), 'little')) == [0x1000, 0x1004, 0x100c]
assert list(decode_relr(words(0x1000, 1, 0x2000), 'little')) == [0x1000, 0x2000]
assert page_set(4095, 4) == {0, 1}
for bad in (words(1), words(0x1002), words(0x1000, 0x1000), b'\0'):
    try:
        list(decode_relr(bad, 'little'))
    except ValueError:
        pass
    else:
        raise AssertionError('invalid RELR stream accepted')
print('ELF32 RELR decoder tests PASS')
