"""Exercise the actual C++ loader with valid, missing and damaged records."""
import importlib.util
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('archive_builder', ROOT / 'tools/build_deko_shader_archive.py')
BUILDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILDER)
CHECK = ROOT / 'out/deko-archive-tools/check.exe'


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        glsl = b'#version 460\nvoid main() {}\n'
        self.dksh = b'DKSH' + bytes(20) # format fixture, never submitted to a GPU
        self.blob = struct.pack('<4I', 0x334b4442, 4, len(glsl), len(self.dksh)) + glsl + self.dksh
        self.path = self.folder / 'valid.eotd'
        BUILDER.write_archive(self.path, [([
            BUILDER.payload(0, 4, 1, self.blob),
            BUILDER.payload(0, 4, 2, self.blob),
            BUILDER.payload(1, 4, 3, self.dksh)], len(glsl)*2, 3, 0)])
        self.env = dict(os.environ)
        self.env['PATH'] = 'F:/msys2/mingw64/bin;' + self.env.get('PATH', '')

    def run_check(self, path, *args):
        self.assertTrue(CHECK.exists(), 'build tools/deko_shader_archive_check.cpp first')
        return subprocess.run([str(CHECK), str(path), *map(str, args)], env=self.env,
                              capture_output=True, text=True)

    def damaged(self, mutate, repair_index=False):
        data = bytearray(self.path.read_bytes())
        mutate(data)
        if repair_index:
            struct.pack_into('<I', data, 48, zlib.crc32(data[64:64+3*48]))
        path = self.folder / 'damaged.eotd'
        path.write_bytes(data)
        return path

    def test_all_and_exact_round_trip(self):
        result = self.run_check(self.path)
        self.assertEqual(result.returncode, 0, result.stderr)
        for kind, key, expected in [('blob', 1, self.blob), ('cache', 3, self.dksh)]:
            output = self.folder / (kind + '.bin')
            result = self.run_check(self.path, kind, f'{key:x}', 0, output)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(output.read_bytes(), expected)

    def test_missing_output_does_not_substitute_trimmed(self):
        output = self.folder / 'missing.bin'
        result = self.run_check(self.path, 'blob', '1', 2, output)
        self.assertEqual(result.returncode, 1)
        self.assertFalse(output.exists())

    def test_same_hash_distinct_output_variants(self):
        full=BUILDER.payload(0,4,1,self.blob)
        full[0]['output']=1
        velocity=BUILDER.payload(0,4,1,self.blob)
        velocity[0]['output']=3
        path=self.folder/'outputs.eotd'
        BUILDER.write_archive(path,[([BUILDER.payload(0,4,1,self.blob),full,velocity],0,3,0)])
        for output_kind in (0,1,3):
            output=self.folder/f'output-{output_kind}.bin'
            result=self.run_check(path,'blob','1',output_kind,output)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(output.read_bytes(),self.blob)
        self.assertEqual(self.run_check(path,'blob','1',2,self.folder/'missing-output').returncode,1)

    def test_payload_corruption_preserves_caller_output(self):
        path = self.damaged(lambda b: b.__setitem__(-1, b[-1] ^ 1))
        result = self.run_check(path, 'cache', '3', 0, self.folder / 'bad.bin')
        self.assertEqual(result.returncode, 1) # checker returns 3 if sentinel output changed

    def test_bad_index_checksum(self):
        path = self.damaged(lambda b: b.__setitem__(64+40, b[64+40] ^ 1))
        self.assertEqual(self.run_check(path).returncode, 1)

    def test_out_of_bounds_offset_with_valid_index_crc(self):
        path = self.damaged(lambda b: struct.pack_into('<Q', b, 64+24, 0xfffffffffffffff0), True)
        result = self.run_check(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn('invalid shader record', result.stderr)

    def test_duplicate_keys_with_valid_index_crc(self):
        path = self.damaged(lambda b: struct.pack_into('<Q', b, 64+48+8, 1), True)
        result = self.run_check(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn('duplicate', result.stderr)

    def test_overlapping_payloads_with_valid_index_crc(self):
        def mutate(data):
            offset = struct.unpack_from('<Q', data, 64+24)[0]
            struct.pack_into('<Q', data, 64+48+24, offset)
        path = self.damaged(mutate, True)
        self.assertEqual(self.run_check(path).returncode, 1)

    def test_truncated_archive(self):
        path = self.damaged(lambda b: b.pop())
        self.assertEqual(self.run_check(path).returncode, 1)

    def test_malformed_blob_even_with_valid_compression_and_checksums(self):
        raw = bytearray(self.blob)
        struct.pack_into('<I', raw, 8, 0xffffffff)
        path = self.folder / 'malformed.eotd'
        BUILDER.write_archive(path, [([BUILDER.payload(0, 4, 1, raw)], 0, 1, 0)])
        self.assertEqual(self.run_check(path).returncode, 1)

    def test_preexisting_temporary_file_is_preserved(self):
        output = self.folder / 'another.eotd'
        spool = output.with_suffix('.eotd.payload.tmp')
        spool.write_bytes(b'preserve')
        with self.assertRaises(FileExistsError):
            BUILDER.write_archive(output, [])
        self.assertEqual(spool.read_bytes(), b'preserve')

    def test_standard_fnv_vectors(self):
        self.assertEqual(BUILDER.fnv(b''), 0xcbf29ce484222325)
        self.assertEqual(BUILDER.fnv(b'hello'), 0xa430d84680aabd0b)


if __name__ == '__main__':
    unittest.main()
