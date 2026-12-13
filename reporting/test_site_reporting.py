"""Deterministic reporting tests. All inputs are synthetic and remain local."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import run_site_reporting as controller
from export_worker_status import sanitize, uk
from test_export_worker_status import fixture, REV


def report(at='2026-12-02T10:00:00+00:00', attempts=2):
    raw=fixture(); raw['observed_utc']=at; raw['live']['jobs'][0]['attempts']=attempts
    return sanitize(raw,REV)


def accepted(value):
    return {'ok':True, 'readback_verified':True,'observed_at':value['observed_at'],'snapshot_sha256':controller.hashlib.sha256(controller.canonical(value)).hexdigest()}


class ControllerTests(unittest.TestCase):
    def test_duplicate_timestamp_and_timer_wake_do_not_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); first=report()
            controller.reconcile(first,root,accepted)
            last=(root/'last-good.json').read_bytes()
            incoming=report('2026-12-02T11:00:00+00:00')
            incoming['worker']['timer_launches']+=1
            with patch.object(controller.uploader,'upload_report',side_effect=AssertionError('no upload')) as upload:
                receipt=controller.reconcile(incoming,root,upload)
            self.assertEqual(receipt['status'],'unchanged')
            self.assertEqual(receipt['observed_at'],first['observed_at'])
            self.assertEqual(last,(root/'last-good.json').read_bytes())

    def test_failed_publish_preserves_last_good_and_stable_pending_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); controller.reconcile(report(),root,accepted)
            before=(root/'last-good.json').read_bytes()
            next_report=report('2026-12-02T11:00:00+00:00',3)
            with self.assertRaises(controller.ReportingFailure):
                controller.reconcile(next_report,root,lambda s:{'ok':False,'reason':'network_or_tls_unavailable'})
            self.assertEqual(before,(root/'last-good.json').read_bytes())
            newer=report('2026-12-02T12:00:00+00:00',3)
            seen=[]
            def retry(value): seen.append(value); return accepted(value)
            receipt=controller.reconcile(newer,root,retry)
            self.assertEqual(seen[0]['observed_at'],next_report['observed_at'])
            self.assertEqual(receipt['observed_at'],next_report['observed_at'])
            self.assertFalse((root/'pending.json').exists())
            self.assertEqual(seen[0]['counts']['verified_metadata_jobs'],1)

    def test_older_invalid_and_incomplete_readback_do_not_replace_good(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); controller.reconcile(report(),root,accepted)
            before=(root/'last-good.json').read_bytes()
            for incoming in [report('2026-12-01T10:00:00+00:00',3),{**report(),'raw_log':'TEST_ONLY'}]:
                with self.assertRaises(Exception): controller.reconcile(incoming,root,accepted)
                self.assertEqual(before,(root/'last-good.json').read_bytes())
            with self.assertRaises(controller.ReportingFailure):
                controller.reconcile(report('2026-12-02T11:00:00+00:00',3),root,lambda s:{'ok':True})
            self.assertEqual(before,(root/'last-good.json').read_bytes())

    def test_changed_attempt_retains_unique_logical_job_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); controller.reconcile(report(),root,accepted)
            result=controller.reconcile(report('2026-12-02T11:00:00+00:00',3),root,accepted)
            self.assertTrue(result['readback_verified'])
            self.assertEqual(json.loads((root/'last-good.json').read_text())['counts']['verified_metadata_jobs'],1)

    def test_private_state_directory_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); root.chmod(0o755)
            with self.assertRaises(ValueError): controller.run(root,root,REV,'controlled-reporting-only',capture=self.fail,upload=self.fail)

if __name__=='__main__': unittest.main()
