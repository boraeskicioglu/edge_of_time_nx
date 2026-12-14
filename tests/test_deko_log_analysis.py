"""Protect comparisons against mixing modes or double-counting cumulative rows."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('analysis', ROOT / 'tools/analyze_deko_device_logs.py')
ANALYSIS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ANALYSIS)


class LogAnalysisTest(unittest.TestCase):
    def parse(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'test.log'
            path.write_text(text, encoding='utf-8')
            return ANALYSIS.parse(path)

    def test_cumulative_rows_modes_and_resets(self):
        result = self.parse('''
backend=deko3d shader=abc mode=query draws=120 gpu_ms=4.000 submitted_fps=120
backend=deko3d shader=abc mode=query draws=240 gpu_ms=5.000 submitted_fps=120
backend=deko3d shader=abc mode=table draws=120 gpu_ms=3.000 submitted_fps=120
backend=deko3d shader=abc mode=verify draws=120 gpu_ms=99.000 submitted_fps=120
backend=deko3d shader=abc mode=query draws=120 gpu_ms=2.000 submitted_fps=120
backend=deko3d shader=abc mode=query draws=120 gpu_ms=8.000 submitted_fps=120
''')
        modes = result['by_shader_mode']['abc']
        self.assertEqual(len(result['runs']), 5)
        self.assertEqual(modes['query']['draws'], 480)
        self.assertEqual(modes['query']['gpu_ms'], 5)
        self.assertEqual(modes['table']['gpu_ms'], 3)
        self.assertEqual(modes['verify']['gpu_ms'], 99)
        nvk = self.parse('backend=nvk shader=abc draws=120 gpu_ms=4.000 presented_fps=60')
        original, candidates = ANALYSIS.compare(dict(deko3d=result, nvk=nvk))
        self.assertEqual(original['abc']['deko_gpu_ms'], 5)
        self.assertAlmostEqual(candidates['abc']['gpu_time_reduction_percent'], 40)

    def test_old_format_and_unobserved_exit(self):
        result = self.parse('backend=nvk shader=abc draws=120 gpu_ms=4.406 presented_fps=60.0')
        self.assertEqual(result['by_shader']['abc']['gpu_ms'], 4.406)
        self.assertFalse(result['result_pass_marker'])
        self.assertFalse(result['all_observed_clocks_stock'])

    def test_failed_clock_read_not_stock_proof(self):
        result = self.parse('clocks_hz cpu=1020000000 gpu=307200000 mem=1331200000 rc=00000000,00000001,00000000')
        self.assertFalse(result['all_observed_clocks_stock'])

    def test_verifier_and_teardown(self):
        result = self.parse('''txq_verify shader=abc mismatch=0 readback=1
compiler compared=7 mismatches=0
normal exit
unfreed memory blocks
result=FAIL''')
        self.assertEqual(result['txq_verifications'][0]['mismatch'], 0)
        self.assertTrue(result['normal_exit_marker'])
        self.assertTrue(result['device_destroy_error'])
        self.assertFalse(result['result_pass_marker'])


if __name__ == '__main__':
    unittest.main()
