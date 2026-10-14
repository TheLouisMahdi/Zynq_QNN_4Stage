
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import importlib.util
import unittest
import tempfile
import json
from unittest.mock import patch
from pathlib import Path

ROOT = _PROJECT_ROOT / 'code'
SPEC = importlib.util.spec_from_file_location("finalize_reports", ROOT / "04_system/final/finalize_reports.py")
finalize_reports = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(finalize_reports)
SPEC_TIMING = importlib.util.spec_from_file_location('timing_parser', ROOT / '04_system/final/collect_hardware_evidence.py')
timing_parser = importlib.util.module_from_spec(SPEC_TIMING)
SPEC_TIMING.loader.exec_module(timing_parser)
import evidence


class ReportingTests(unittest.TestCase):
    def test_wns_is_not_a_zero_from_other_report_sections(self):
        report = (ROOT.parent / 'fpga/builds/system_p8_idx32/reports/timing_summary.rpt').read_text()
        self.assertEqual(timing_parser.parse_wns(report), .209)
        self.assertEqual(timing_parser.parse_wns(report.replace('0.209', '-0.209')), -.209)
        self.assertIsNone(timing_parser.parse_wns('WNS(ns) TNS(ns)\n0.000 0.000'))
        self.assertIsNone(timing_parser.parse_wns('Design Timing Summary\nWNS(ns) TNS(ns)\n-------\nUNAVAILABLE'))

    def test_stale_source_and_modified_log_cannot_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory) / 'manifest.json'; log = Path(directory) / 'test.log'
            log.write_text('PASS')
            record = {'source_sha256': 'current', 'steps': {'check': {
                'returncode': 0, 'log': str(log), 'log_sha256': evidence.sha(log)}}}
            run.write_text(json.dumps(record))
            with patch.object(evidence, 'RUN', run), patch.object(evidence, 'source_fingerprint', return_value='current'):
                self.assertEqual(evidence.step_status('check'), 'PASS')
                self.assertEqual(evidence.step_status('missing'), 'BLOCKED')
                log.write_text('different run')
                self.assertEqual(evidence.step_status('check'), 'BLOCKED')
            with patch.object(evidence, 'RUN', run), patch.object(evidence, 'source_fingerprint', return_value='new source'):
                self.assertEqual(evidence.step_status('check'), 'BLOCKED')
    def test_required_evidence_must_all_pass(self):
        rows = {
            ("a", "physical"): {"status": "PASS"},
            ("b", "physical"): {"status": "PASS"},
        }
        self.assertEqual(finalize_reports.evidence_status(rows, [("a", "physical"), ("b", "physical")]), "PASS")
        rows[("b", "physical")]["status"] = "FAIL"
        self.assertEqual(finalize_reports.evidence_status(rows, [("a", "physical"), ("b", "physical")]), "FAIL")
        self.assertEqual(finalize_reports.evidence_status(rows, [("missing", "physical")]), "BLOCKED")


if __name__ == "__main__":
    unittest.main()
