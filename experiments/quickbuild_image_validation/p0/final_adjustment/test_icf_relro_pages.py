"""Host-only focused checks for ARM REL/RELR target counting and page extents."""
import importlib.util
import pathlib
import struct
import unittest

PATH = pathlib.Path(__file__).with_name("icf_relro_pages.py")
spec = importlib.util.spec_from_file_location("icf_relro_pages", PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def arm_elf(duplicate=False):
    blob = bytearray(0x220)
    blob[:6] = b"\x7fELF\x01\x01"
    struct.pack_into("<H", blob, 18, 40)  # EM_ARM
    struct.pack_into("<I", blob, 32, 0x100)  # e_shoff
    struct.pack_into("<HH", blob, 46, 40, 2)  # e_shentsize, e_shnum
    struct.pack_into("<10I", blob, 0x100, 0, 9, 2, 0, 0x200, 16, 0, 0, 4, 8)
    struct.pack_into("<10I", blob, 0x128, 0, 19, 2, 0, 0x210, 8, 0, 0, 4, 4)
    struct.pack_into("<II", blob, 0x200, 0x1004, 23)  # R_ARM_RELATIVE
    struct.pack_into("<II", blob, 0x208, 0x2000, 2)  # outside target
    struct.pack_into("<II", blob, 0x210, 0x1004 if duplicate else 0x1008, 0b111)
    return bytes(blob)


class FocusTests(unittest.TestCase):
    def test_arm_rel_relr_and_target_pages(self):
        self.assertEqual(mod.target_relocations(arm_elf(), {"addr": 0x1000, "size": 0x20}), (4, 4, 1))

    def test_duplicate_target_is_error(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            mod.target_relocations(arm_elf(duplicate=True), {"addr": 0x1000, "size": 0x20})

    def test_section_crosses_page(self):
        self.assertEqual(len(mod.pages(0x1fff, 2)), 2)
        self.assertEqual(len(mod.pages(0x1000, 0)), 0)

    def test_reject_wrong_machine(self):
        blob = bytearray(arm_elf())
        struct.pack_into("<H", blob, 18, 183)
        with self.assertRaisesRegex(ValueError, "EM_ARM"):
            mod.target_relocations(blob, {"addr": 0x1000, "size": 0x20})


if __name__ == "__main__":
    unittest.main()
