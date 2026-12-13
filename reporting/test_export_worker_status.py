"""Synthetic, local-only tests. These records must never enter the deployed Site."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from export_worker_status import sanitize, write_report, uk

REV = "1" * 40


def fixture():
    return {
        "observed_utc": "2026-12-02T10:00:00+00:00", "database_hashes_stable": True,
        "snapshot_checks": {"fixture.py": True}, "source_revision": REV, "runtime": "pdac-standing-v2",
        "live": {"settings": {"paused": "1", "pause_reason": "postflight_health"}, "jobs": [{
            "key": "a" * 64, "stream": "PCR-001", "action": "source_qualification_v1", "state": "verified", "attempts": 2,
            "output_checksum_matches": True, "output_hash": "b" * 64,
            "started_at": "2026-12-01T11:00:00Z", "finished_at": "2026-12-01T11:05:00Z",
            "raw_log": "secret", "patient_id": "never publish", "host": "/Users/private"}]},
        "predecessor": {"settings": {"paused": "1", "pause_reason": "operator_pause"}, "jobs": []},
        "schedule": {"returncode": 0, "expected_control": True, "expected_action": True, "interval_seconds": 900, "active_count": 0, "runs": 257, "last_exit_code": 0},
        "model-status.json": {"value": {"state": "paused_unprotected_subscription_reserve", "model_calls": 0}},
    }


class ExportTests(unittest.TestCase):
    def test_whitelist_drops_unapproved_content(self):
        report = sanitize(fixture(), REV)
        text = json.dumps(report)
        for forbidden in ("raw_log", "patient_id", "secret", "/Users/private", '"host"'):
            self.assertNotIn(forbidden, text)

    def test_retry_is_one_logical_result(self):
        report = sanitize(fixture(), REV)
        self.assertEqual(report["counts"]["verified_metadata_jobs"], 1)
        self.assertEqual(report["jobs"][0]["attempts"], 2)

    def test_exact_duplicate_does_not_double_count(self):
        raw = fixture(); raw["live"]["jobs"].append(copy.deepcopy(raw["live"]["jobs"][0]))
        self.assertEqual(sanitize(raw, REV)["counts"]["verified_metadata_jobs"], 1)

    def test_conflicting_duplicate_fails_closed(self):
        raw = fixture(); row = copy.deepcopy(raw["live"]["jobs"][0]); row["attempts"] = 3; raw["live"]["jobs"].append(row)
        with self.assertRaises(ValueError): sanitize(raw, REV)

    def test_bad_output_hash_refuses_verified_claim(self):
        raw = fixture(); raw["live"]["jobs"][0]["output_checksum_matches"] = False
        with self.assertRaises(ValueError): sanitize(raw, REV)

    def test_inconsistent_capture_rejected(self):
        raw = fixture(); raw["database_hashes_stable"] = False
        with self.assertRaises(ValueError): sanitize(raw, REV)

    def test_modified_installed_source_rejected(self):
        raw = fixture(); raw["snapshot_checks"]["fixture.py"] = False
        with self.assertRaises(ValueError): sanitize(raw, REV)

    def test_unknown_action_never_forwards_payload(self):
        raw = fixture(); raw["live"]["jobs"][0]["action"] = "sensitive:payload"
        with self.assertRaises(ValueError): sanitize(raw, REV)

    def test_timer_success_does_not_release_pause(self):
        report = sanitize(fixture(), REV)
        self.assertEqual(report["worker"]["state"], "paused")
        self.assertEqual(report["next_target"]["state"], "queued_behind_pause")
        self.assertIsNone(report["observation_interval_seconds"])

    def test_absent_timer_does_not_assert_global_absence(self):
        raw = fixture(); raw["schedule"] = {"returncode": 113, "service_not_found": True}
        report = sanitize(raw, REV)
        self.assertEqual(report["worker"]["timer_observation"], "queried_service_not_found")
        self.assertIsNone(report["worker"]["active_invocations"])

    def test_failed_commissioning_is_not_activation(self):
        raw = fixture(); raw["runtime"] = "pdac-standing-v3"
        raw["commissioning.json"] = {"status": "failed_paused", "cycle": {"status": "partial", "worker": {"status": "verified", "post_health": True}}}
        report = sanitize(raw, REV)
        self.assertEqual(report["next_target"]["state"], "queued_behind_failed_commissioning")
        self.assertTrue(report["commissioning"]["selected_output_verified"])
        self.assertEqual(report["worker"]["state"], "paused")

    def test_gmt_and_bst(self):
        self.assertTrue(uk("2026-12-02T10:00:00Z").endswith("10:00:00 GMT"))
        self.assertTrue(uk("2026-06-02T10:00:00Z").endswith("11:00:00 BST"))

    def test_newer_snapshot_updates_without_counting_retry_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "snapshot.json"
            old = sanitize(fixture(), REV); write_report(old, output)
            raw = fixture(); raw["observed_utc"] = "2026-12-02T11:00:00+00:00"; raw["live"]["jobs"][0]["attempts"] = 3
            newer = sanitize(raw, REV); write_report(newer, output)
            stored = json.loads(output.read_text())
            self.assertEqual(stored["observed_at"], newer["observed_at"])
            self.assertEqual(stored["counts"]["verified_metadata_jobs"], 1)
            self.assertEqual(stored["jobs"][0]["attempts"], 3)

    def test_failed_old_or_conflicting_refresh_preserves_previous(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "snapshot.json"
            old = sanitize(fixture(), REV); write_report(old, output); before = output.read_bytes()
            stale = copy.deepcopy(old); stale["observed_at"] = "2026-12-01T10:00:00+00:00"
            with self.assertRaises(ValueError): write_report(stale, output)
            self.assertEqual(before, output.read_bytes())
            conflict = copy.deepcopy(old); conflict["counts"]["verified_metadata_jobs"] = 99
            with self.assertRaises(ValueError): write_report(conflict, output)
            self.assertEqual(before, output.read_bytes())



# Additional Dec 4 tests use temporary synthetic metadata only. They never read
# the installed worker, network, credentials or biological measurements.
from datetime import datetime, timedelta, timezone
import hashlib
from unittest.mock import patch
import types
from export_worker_status import (
    validate_report, verify_review, verify_reporting_wrapper, capture_v8,
    V8_REVISION, V8_CONFIG, canonical, key_for, digest, REPORT_SCHEMA,
)


def synthetic_lineage(root):
    root.mkdir(exist_ok=True)
    def put(relative, value):
        path = root / relative; path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(canonical(value) + b"\n")
        return path
    protocol_path = put("snapshot/protocols.json", {})
    blob_bytes = b'{"synthetic":"public metadata only"}'
    input_hash = hashlib.sha256(blob_bytes).hexdigest()
    blob = root / "inputs" / (input_hash + ".blob"); blob.parent.mkdir(); blob.write_bytes(blob_bytes)
    metadata = {"source_id": "MED:123", "origin": "Europe PMC index"}
    source = {"role": "public_metadata", "format": "europepmc_core", "source_id": "MED:123",
              "sha256": input_hash, "size_bytes": len(blob_bytes), "metadata_sha256": key_for(metadata)}
    identity = {"mode": "real", "assignment_type": "source_qualification", "stream": "PCR-002",
                "question_id": "synthetic-question", "protocol_version": "source-qualification-v1", "protocol_sha256": "9" * 64,
                "inputs": [{"role": source["role"], "format": source["format"], "source_id": source["source_id"], "evidence_identity_sha256": source["metadata_sha256"]}]}
    scientific = key_for(identity)
    manifest = {k: identity[k] for k in ("mode", "assignment_type", "stream", "question_id", "protocol_version", "protocol_sha256")}
    manifest.update(inputs=[source], scientific_key=scientific, action="source_qualification_v1", priority_inputs={"priority": 2}, locked_at="2026-12-03T10:00:00Z")
    manifest_path = put("admissions/" + scientific + ".json", manifest)
    spec = {"stream": "PCR-002", "protocol": manifest["protocol_version"] + ":" + manifest["protocol_sha256"], "priority": 2,
            "action": "source_qualification_v1", "scientific_key": scientific, "manifest_sha256": key_for(manifest), "input_sha256": input_hash}
    job_id = key_for(spec)
    result = {"verified": True, "classification": "public_source_metadata_qualification", "source_payload_sha256": input_hash,
              "source_metadata": metadata, "verification": {"basis": "same pinned metadata response", "external_outcome_access": "none", "independent_reader": "SQLite JSON"},
              "evidence_decision": {"human_scientific_review_required": True}}
    result_path = put("results/" + job_id + ".json", result)
    job = {"key": job_id, "spec": json.dumps(spec), "state": "verified", "attempts": 1, "output_hash": digest(result_path)}
    evidence = [{"id": "evidence:" + str(i) * 64, "stream": f"PCR-{i:03d}"} for i in range(1, 6)]
    candidate = {"id": "b" * 64, "stream": "PCR-002", "source_id": "MED:123", "blob_sha": input_hash,
                 "bytes": len(blob_bytes), "evidence_id": evidence[1]["id"]}
    content = {"runtime_revision": V8_REVISION, "evidence": evidence, "candidates": [candidate]}
    packet_id = key_for(content)
    packet = {"packet_id": packet_id, "content": content, "observed_at": "2026-12-03T09:00:00Z",
              "runtime_binding": {"config_sha256": V8_CONFIG, "root": str(root), "protocol_source_sha256": digest(protocol_path)}}
    proposal = {"packet_id": packet_id, "assessments": [{"stream": x["stream"], "disposition": "continue_metadata" if x["stream"] == "PCR-002" else "hold", "evidence_ids": [x["id"]]} for x in evidence],
                "next_actions": [{"candidate_id": candidate["id"], "evidence_ids": [candidate["evidence_id"]]}]}
    put("reviews/" + packet_id + "/evidence.json", packet)
    proposal_path = put("reviews/" + packet_id + "/proposal.json", {"proposal": proposal, "origin": "production_model", "scientific_approval": False})
    admission = {"key": job_id, "scientific_key": scientific, "state": "queued", "enqueued": True}
    row = {"id": packet_id, "created": 1796288400, "status": "applied", "origin": "production_model", "packet": json.dumps(packet), "response": canonical(proposal).decode(), "job_key": job_id, "receipt": json.dumps(admission)}
    attempt = {"kind": "production", "outcome": "accepted", "started": 1796288400, "dispatch_started": 1796288401, "completed": 1796288403, "purpose": "commissioning_recovery"}
    cycle_receipt = {"status": "partial", "worker": {"key": job_id, "status": "verified", "post_health": True}, "review_admission": {"status": "applied", "packet_id": packet_id, "selected_admission": admission},
                     "research_review": {"status": "not_due"}, "review_reasoning": {"status": "no_pending_review"}, "model_calls": 0}
    put("cycles/154.json", cycle_receipt)
    cycle = {"id": 154, "started": 1796292160, "finished": 1796292429, "trigger": "launchd", "receipt": json.dumps(cycle_receipt)}
    return {"root": root, "row": row, "attempt": attempt, "jobs": {job_id: job}, "cycles": [cycle], "manifest_path": manifest_path, "result_path": result_path, "blob": blob, "proposal_path": proposal_path}


def verify_fixture(fixture):
    return verify_review(fixture["root"], fixture["row"], fixture["attempt"], fixture["jobs"], fixture["cycles"], {})


class V8LineageTests(unittest.TestCase):
    def test_complete_metadata_chain_positive_control(self):
        with tempfile.TemporaryDirectory() as td:
            f = synthetic_lineage(Path(td)); report = verify_fixture(f)
            self.assertTrue(report["lineage"]["verified"])
            self.assertEqual(report["lineage"]["job_attempts"], 1)
            self.assertEqual(report["ranked_candidates"][0]["source_id"], "MED:123")
            self.assertEqual(report["lineage"]["applied_cycle"]["trigger"], "launchd")
            self.assertNotIn("synthesis", json.dumps(report))

    def test_changed_packet_content_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            f = synthetic_lineage(Path(td)); packet = json.loads(f["row"]["packet"]); packet["content"]["runtime_revision"] = "0" * 40; f["row"]["packet"] = json.dumps(packet)
            with self.assertRaises(ValueError): verify_fixture(f)

    def test_changed_selected_proposal_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            f = synthetic_lineage(Path(td)); proposal = json.loads(f["row"]["response"]); proposal["next_actions"] = []; f["row"]["response"] = json.dumps(proposal)
            with self.assertRaises(ValueError): verify_fixture(f)

    def test_manifest_corruption_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            f = synthetic_lineage(Path(td)); manifest = json.loads(f["manifest_path"].read_text()); manifest["stream"] = "PCR-003"; f["manifest_path"].write_text(json.dumps(manifest))
            with self.assertRaises(ValueError): verify_fixture(f)

    def test_metadata_blob_corruption_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            f = synthetic_lineage(Path(td)); f["blob"].write_bytes(b'bad')
            with self.assertRaises(ValueError): verify_fixture(f)

    def test_result_corruption_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            f = synthetic_lineage(Path(td)); result = json.loads(f["result_path"].read_text()); result["verified"] = False; f["result_path"].write_text(json.dumps(result))
            with self.assertRaises(ValueError): verify_fixture(f)

    def test_clinical_label_cannot_replace_metadata(self):
        with tempfile.TemporaryDirectory() as td:
            f = synthetic_lineage(Path(td)); result = json.loads(f["result_path"].read_text()); result["classification"] = "clinical_validation"; f["result_path"].write_text(json.dumps(result)); next(iter(f["jobs"].values()))["output_hash"] = digest(f["result_path"])
            with self.assertRaises(ValueError): verify_fixture(f)

    def test_no_independent_reader_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            f = synthetic_lineage(Path(td)); result = json.loads(f["result_path"].read_text()); result["verification"]["independent_reader"] = "none"; f["result_path"].write_text(json.dumps(result)); next(iter(f["jobs"].values()))["output_hash"] = digest(f["result_path"])
            with self.assertRaises(ValueError): verify_fixture(f)

    def test_cycle_ledger_file_mismatch_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            f = synthetic_lineage(Path(td)); (Path(td) / 'cycles/154.json').write_text('{}')
            with self.assertRaises(ValueError): verify_fixture(f)

    def test_missing_or_duplicate_applied_cycle_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            f = synthetic_lineage(Path(td)); f["cycles"].append(copy.deepcopy(f["cycles"][0]))
            with self.assertRaises(ValueError): verify_fixture(f)
            f["cycles"] = []
            with self.assertRaises(ValueError): verify_fixture(f)

    def test_unaccepted_review_cannot_claim_applied_lineage(self):
        with tempfile.TemporaryDirectory() as td:
            f = synthetic_lineage(Path(td)); f["attempt"]["outcome"] = "rejected"
            with self.assertRaises(ValueError): verify_fixture(f)

    def test_reading_lineage_does_not_change_receipts(self):
        with tempfile.TemporaryDirectory() as td:
            f = synthetic_lineage(Path(td)); before = {str(p): p.read_bytes() for p in Path(td).rglob('*') if p.is_file()}
            verify_fixture(f)
            self.assertEqual(before, {str(p): p.read_bytes() for p in Path(td).rglob('*') if p.is_file()})

    def test_unknown_runtime_revision_rejected_before_databases(self):
        with tempfile.TemporaryDirectory() as td:
            r = Path(td) / 'pdac-standing-v8'; r.mkdir(); (r / 'config.json').write_text(json.dumps({'source_revision':'0'*40}))
            with self.assertRaises(ValueError): capture_v8(r, run=self.fail)
            self.assertEqual([p.name for p in r.iterdir()], ['config.json'])


class SharedSchemaTests(unittest.TestCase):
    def report(self):
        return sanitize(fixture(), REV)

    def test_existing_v2_report_remains_compatible(self):
        self.assertEqual(validate_report(self.report()), self.report())

    def test_unknown_nested_fields_and_arbitrary_prose_rejected(self):
        for mutate in (
            lambda d: d['worker'].update(raw_log='hidden'),
            lambda d: d['jobs'][0].update(patient_id='hidden'),
            lambda d: d['next_target'].update(task='unreviewed model prose'),
            lambda d: d.update(credentials='hidden'),
        ):
            d = self.report(); mutate(d)
            with self.assertRaises(ValueError): validate_report(d)

    def test_invalid_counts_and_missing_checksum_rejected(self):
        for mutate in (
            lambda d: d['counts'].update(verified_metadata_jobs=2),
            lambda d: d['counts']['metadata_by_strand'].update({'PCR-001':2}),
            lambda d: d['jobs'][0].update(result_sha256=None),
            lambda d: d['jobs'][0].update(result_verified=False),
        ):
            d = self.report(); mutate(d)
            with self.assertRaises(ValueError): validate_report(d)

    def test_identical_duplicate_is_idempotent_not_two_results(self):
        d = self.report(); d['jobs'].append(copy.deepcopy(d['jobs'][0]))
        checked = validate_report(d)
        self.assertEqual(len(checked['jobs']), 1)
        self.assertEqual(checked['counts']['verified_metadata_jobs'], 1)
        self.assertEqual(len(d['jobs']), 2)

    def test_conflicting_duplicate_rejected(self):
        d = self.report(); duplicate = copy.deepcopy(d['jobs'][0]); duplicate['attempts'] += 1; d['jobs'].append(duplicate)
        with self.assertRaises(ValueError): validate_report(d)

    def test_future_observation_and_london_label_mismatch_rejected(self):
        d = self.report(); d['observed_at'] = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(); d['observed_london'] = uk(d['observed_at'])
        with self.assertRaises(ValueError): validate_report(d)
        d = self.report(); d['observed_london'] = '02 Dec 2026, 11:00:00 GMT'
        with self.assertRaises(ValueError): validate_report(d)

    def test_feed_claim_requires_verified_wrapper(self):
        d = self.report(); d['refresh_mode'] = 'scheduled_readonly_export'; d['observation_interval_seconds'] = 900
        with self.assertRaises(ValueError): validate_report(d)

    def test_v8_requires_review_and_historical_custody(self):
        d = self.report(); d['worker']['id'] = 'pdac-standing-v8'; d['worker']['installed_revision'] = V8_REVISION
        with self.assertRaises(ValueError): validate_report(d)

    def test_nan_boolean_counts_and_duplicate_schema_tricks_rejected(self):
        for count in (True, -1, 1.0, float('nan')):
            d = self.report(); d['counts']['verified_metadata_jobs'] = count
            with self.assertRaises(ValueError): validate_report(d)


class ReportingWrapperTests(unittest.TestCase):
    def test_exact_hash_bound_manifest_positive_control(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve() / 'pdac-standing-v8'; manifest_path = Path(td).resolve() / 'manifest.json'; checksum = 'a' * 64
            original = ['/approved/python', '-B', str(root / 'snapshot/control.py'), '--root', str(root), 'scheduled-cycle']
            actual = ['/approved/python', '-B', '/approved/launch_reporting.py', 'launch', '--manifest', str(manifest_path), '--manifest-sha256', checksum]
            manifest = {'runtime_root': str(root), 'source_revision': V8_REVISION, 'config_sha256': V8_CONFIG, 'original_program_arguments': original, 'report_source_revision': REV}
            fake = types.SimpleNamespace(read_manifest=lambda p, sha: manifest if sha == checksum else None, original_identity=lambda m: None, reporter_identity=lambda m: None, wrapped_arguments=lambda m, p, sha: actual)
            with patch.dict('sys.modules', {'launch_reporting': fake}):
                self.assertEqual(verify_reporting_wrapper(root, {'python': '/approved/python'}, actual, manifest_path, 900)['manifest_sha256'], checksum)
                with self.assertRaises(ValueError): verify_reporting_wrapper(root, {'python': '/approved/python'}, actual, manifest_path, 600)
                with self.assertRaises(ValueError): verify_reporting_wrapper(root, {'python': '/changed/python'}, actual, manifest_path, 900)
                with self.assertRaises(ValueError): verify_reporting_wrapper(root, {'python': '/approved/python'}, actual[:-1] + ['untrusted'], manifest_path, 900)

    def test_wrapper_code_identity_failure_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve() / 'pdac-standing-v8'; path = Path(td).resolve() / 'manifest.json'; checksum='a'*64
            args=['/python','-B','/launch_reporting.py','launch','--manifest',str(path),'--manifest-sha256',checksum]
            m={'runtime_root':str(root),'source_revision':V8_REVISION,'config_sha256':V8_CONFIG,'original_program_arguments':['/python','-B',str(root/'snapshot/control.py'),'--root',str(root),'scheduled-cycle'],'report_source_revision':REV}
            def fail(_): raise ValueError('changed wrapper')
            fake=types.SimpleNamespace(read_manifest=lambda *a:m,original_identity=lambda m:None,reporter_identity=fail,wrapped_arguments=lambda *a:args)
            with patch.dict('sys.modules', {'launch_reporting':fake}):
                with self.assertRaises(ValueError): verify_reporting_wrapper(root,{'python':'/python'},args,path,900)



def full_synthetic_v8_report(root):
    f = synthetic_lineage(root)
    review = verify_fixture(f)
    raw = fixture()
    raw.update(runtime='pdac-standing-v8', source_revision=V8_REVISION, config_sha256=V8_CONFIG)
    raw['live']['settings'] = {'paused':'0','pause_reason':''}
    job = raw['live']['jobs'][0]
    job.update(key=review['lineage']['job_id'], stream='PCR-002', attempts=1, output_hash=review['lineage']['result_sha256'])
    counts = {'reservations':1,'dispatch_attempts':1,'completed':1,'accepted':1}
    zero = {k:0 for k in counts}
    raw['review_lane'] = {'state':'active','updated_at':'2026-12-03T09:47:22Z','pilot_id':review['id'],'counts':counts,
       'purpose_counts':{'initial_commissioning':dict(zero),'commissioning_recovery':dict(counts),'routine':dict(zero)},'reviews':[review], 'last_cycle':review['lineage']['applied_cycle']}
    raw['health_gate']={'observed_at':'2026-12-03T22:55:00Z','healthy':False,'reasons':['household_service'],'receipt_sha256':'c'*64}
    raw['inherited_custody']={'history_sha256':'d'*64,'preparation_sha256':'e'*64,'original_archive_id':'f'*64,
         'original_archive_result_sha256':'1'*64,'original_archive_attempts':1,'original_pause_recorded':True,'historical_holds_retained':3}
    raw['model-status.json']['value']={'state':'active','model_calls':1}
    return sanitize(raw,REV)


class FullV8ReportTests(unittest.TestCase):
    def test_v8_full_report_positive_control(self):
        with tempfile.TemporaryDirectory() as td:
            d=full_synthetic_v8_report(Path(td)); checked=validate_report(d)
            self.assertEqual(checked['review_lane']['counts']['accepted'],1)
            self.assertEqual(checked['counts']['verified_metadata_jobs'],1)
            self.assertEqual(checked['counts']['verified_synthetic_reproductions'],1)
            self.assertIsNone(checked['preserved_holds']['original_worker_paused'])
            self.assertEqual(checked['next_target']['state'],'eligible_when_health_gate_passes')

    def test_v8_fixture_model_origin_is_excluded(self):
        with tempfile.TemporaryDirectory() as td:
            d=full_synthetic_v8_report(Path(td));d['review_lane']['reviews'][0]['origin']='fixture'
            with self.assertRaises(ValueError):validate_report(d)

    def test_v8_altered_lineage_or_model_counters_rejected(self):
        for mutate in (
            lambda d:d['review_lane']['counts'].update(accepted=2),
            lambda d:d['review_lane']['reviews'][0]['lineage'].update(job_id='0'*64),
            lambda d:d['review_lane']['reviews'][0]['lineage'].update(result_sha256='0'*64),
            lambda d:d['review_lane']['reviews'][0]['lineage'].update(job_attempts=2),
            lambda d:d['review_lane']['reviews'][0]['lineage'].update(accepted_response_sha256='private-prose'),
            lambda d:d['review_lane']['reviews'][0]['ranked_candidates'][0].update(source_id='https://private.invalid'),
            lambda d:d['review_lane']['reviews'][0].update(synthesis='private model prose'),
        ):
            with tempfile.TemporaryDirectory() as td:
                d=full_synthetic_v8_report(Path(td));mutate(d)
                with self.assertRaises(ValueError):validate_report(d)

    def test_v8_historical_original_cannot_be_current_claim(self):
        with tempfile.TemporaryDirectory() as td:
            d=full_synthetic_v8_report(Path(td));d['preserved_holds']['original_worker_paused']=True
            with self.assertRaises(ValueError):validate_report(d)

    def test_v8_scheduled_report_needs_manifest_receipt(self):
        with tempfile.TemporaryDirectory() as td:
            d=full_synthetic_v8_report(Path(td));d['refresh_mode']='scheduled_readonly_export';d['observation_interval_seconds']=900
            d['worker']['timer_observation']='registered_verified_reporting_wrapper'
            d['refresh_explanation']=REPORT_SCHEMA['properties']['refresh_explanation']['enum'][1]
            with self.assertRaises(ValueError):validate_report(d)
            d['reporting']={'manifest_sha256':'a'*64,'trigger':'after_existing_worker','interval_seconds':900}
            self.assertEqual(validate_report(d)['refresh_mode'],'scheduled_readonly_export')




class PinnedSourceEnumContractTests(unittest.TestCase):
    """Inspect repository source syntax only; never import or execute worker code."""
    def tree(self, filename):
        import ast
        source = Path(__file__).resolve().parents[1] / 'phase2/pdac' / filename
        return ast.parse(source.read_text())

    def test_health_reason_allowlist_preserves_historical_household_receipts(self):
        import ast
        from export_worker_status import HEALTH_REASONS
        probe = next(n for n in self.tree('health.py').body if isinstance(n, ast.FunctionDef) and n.name == 'probe')
        emitted = set()
        for node in ast.walk(probe):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == 'reasons' and node.func.attr == 'append':
                self.assertIsInstance(node.args[0], ast.Constant)
                emitted.add(node.args[0].value)
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.List):
                for target in node.targets:
                    if isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant) and target.slice.value == 'reasons':
                        emitted.update(x.value for x in node.value.elts if isinstance(x, ast.Constant))
        # Retained receipts from the old installed worker can still have this reason.
        self.assertEqual(HEALTH_REASONS - emitted, {"household_service"})
        self.assertFalse(emitted - HEALTH_REASONS)
        self.assertEqual(len(emitted), 6)

    def test_review_control_states_match_source_exactly(self):
        import ast
        from export_worker_status import REVIEW_CONTROL_STATES
        states = {node.args[2].value for node in ast.walk(self.tree('review.py'))
                  if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == '_control'
                  and len(node.args) > 2 and isinstance(node.args[2], ast.Constant)}
        self.assertEqual(REVIEW_CONTROL_STATES, states)
        self.assertIn('pilot_passed', states)
        self.assertNotIn('pilot_accepted', states)

    def test_all_real_health_reasons_render_and_legacy_guesses_fail(self):
        from export_worker_status import HEALTH_REASONS
        for reason in HEALTH_REASONS:
            with tempfile.TemporaryDirectory() as td:
                report = full_synthetic_v8_report(Path(td)); report['health_gate']['reasons'] = [reason]
                self.assertEqual(validate_report(report)['health_gate']['reasons'], [reason])
        for guessed in ('memory_available','disk_space','runtime_storage','other_research_busy'):
            with tempfile.TemporaryDirectory() as td:
                report = full_synthetic_v8_report(Path(td)); report['health_gate']['reasons'] = [guessed]
                with self.assertRaises(ValueError): validate_report(report)

    def test_real_cycle_outcomes_are_preserved_without_authority_changes(self):
        from export_worker_status import clean_cycle
        row={'id':1,'started':1796292160,'finished':1796292429,'trigger':'launchd'}
        row['receipt']=json.dumps({'status':'interrupted','worker':{'status':'idle'},'research_review':{'status':'review_fault'},'review_reasoning':{'status':'attempt_budget_exhausted'},'review_admission':{'status':'reconciliation_pending'}})
        result=clean_cycle(row)
        self.assertEqual(result['state'],'interrupted')
        self.assertEqual(result['worker_state'],'idle')
        self.assertEqual(result['review_staging'],'review_fault')
        self.assertEqual(result['review_reasoning'],'attempt_budget_exhausted')
        self.assertEqual(result['review_admission'],'reconciliation_pending')


if __name__ == "__main__": unittest.main()
