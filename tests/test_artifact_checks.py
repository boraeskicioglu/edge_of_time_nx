"""Regression checks for malformed boot artifacts, using the actual probe build."""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from check_switch_build import validate_elf, validate_nro

class BootArtifactChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.elf = (ROOT / "out/nx/eot-nx-probe.elf").read_bytes()
        cls.nro = (ROOT / "out/nx/eot-nx-probe.nro").read_bytes()

    def test_actual_build_is_valid(self):
        validate_elf(self.elf)
        validate_nro(self.nro)

    def test_wrong_cpu_is_rejected(self):
        data = bytearray(self.elf)
        struct.pack_into("<H", data, 18, 62)
        with self.assertRaises(ValueError):
            validate_elf(data)

    def test_startup_not_at_zero_is_rejected(self):
        data = bytearray(self.elf)
        struct.pack_into("<Q", data, 24, 0x1000)
        with self.assertRaises(ValueError):
            validate_elf(data)

    def test_truncated_elf_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_elf(self.elf[:32])

    def test_invalid_nro_magic_is_rejected(self):
        data = bytearray(self.nro)
        data[0x10:0x14] = b"WRNG"
        with self.assertRaises(ValueError):
            validate_nro(data)

    def test_out_of_bounds_segment_is_rejected(self):
        data = bytearray(self.nro)
        struct.pack_into("<I", data, 0x24, 0xFFFFFFFF)
        with self.assertRaises(ValueError):
            validate_nro(data)

    def test_overlapping_segments_are_rejected(self):
        data = bytearray(self.nro)
        struct.pack_into("<I", data, 0x28, 0)
        with self.assertRaises(ValueError):
            validate_nro(data)

    def test_truncated_asset_header_is_rejected(self):
        size = struct.unpack_from("<I", self.nro, 0x18)[0]
        with self.assertRaises(ValueError):
            validate_nro(self.nro[:size + 4])

    def test_out_of_bounds_asset_is_rejected(self):
        data = bytearray(self.nro)
        size = struct.unpack_from("<I", data, 0x18)[0]
        struct.pack_into("<Q", data, size + 8, len(data) + 1)
        with self.assertRaises(ValueError):
            validate_nro(data)

if __name__ == "__main__":
    unittest.main()
