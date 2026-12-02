"""v3 provider-partial recovery preparation in disposable fixture runtimes."""
from contextlib import closing
from pathlib import Path
import sqlite3
from unittest.mock import patch

import pytest

from pdac import ledger, runner, standing, commissioning
from pdac.common import atomic, digest, key_for, read
from pdac.commissioning import blocked_reason
from test_v2_preparation import fixture, preparation, REVISION, run, settings
REAL_RESUME = runner.resume


@pytest.fixture
def stopped(fixture):
    f = fixture
    with closing(sqlite3.connect(f.old / 'programme.sqlite3')) as db, db:
        db.executemany("INSERT INTO cycles(id,started,finished,trigger,receipt) VALUES(?,1,2,'launchd','{}')", [(i,) for i in range(2, 152)])
    run(f)  # Original v2 mode remains independently covered and unchanged.
    v2, v3 = f.old, f.new
    cfg = read(v3 / 'config.json');cfg['source_revision'] = preparation.RECOVERY_REVISION
    atomic(v3 / 'config.json', cfg)
    previous = read(v3 / 'preparation.json')
    previous.update(new_revision=preparation.RECOVERY_REVISION, new_config_sha256=digest(v3 / 'config.json'))
    atomic(v3 / 'preparation.json', previous)
    for name in ['cycle.lock', 'dispatcher.lock']:(v3 / name).touch()
    (v3 / 'cycles').mkdir(exist_ok=True)
    scientific_key = key_for({'recovery_selected_fixture': True})
    manifest = {'scientific_key': scientific_key, 'fixture': True, 'locked_at': '1970-01-01T00:00:02+00:00'}
    atomic(v3 / 'admissions' / (scientific_key + '.json'), manifest)
    spec = {'action': 'source_qualification_v1', 'scientific_key': scientific_key,
            'manifest_sha256': key_for(manifest), 'stream': 'PCR-001', 'protocol': 'source-qualification-v1:fixture',
            'priority': 1, 'input_sha256': 'd' * 64}
    with closing(ledger.connect(v3)) as db:
        ledger.setting(db, 'pause_reason', 'commissioning_failed');ledger.setting(db, 'pilot_verified', '1')
        key = ledger.add(db, spec);output = v3 / 'results' / (key + '.json')
        atomic(output, {'verified': True, 'fixture': 'new qualification'})
        ledger.finish(db, key, 'verified', output_hash=digest(output))
        with db:
            db.execute('UPDATE jobs SET attempts=1 WHERE key=?', (key,))
            db.execute("INSERT INTO attempts(job_key,started,ended,outcome,elapsed) VALUES(?,3,4,'verified',1)", (key,))
    cycle = {'status': 'partial', 'reason': 'partial', 'source_revision': preparation.RECOVERY_REVISION,
             'cycle_id': 152, 'trigger': 'commissioning', 'model_calls': 0, 'additional_spend_gbp': 0,
             'worker': {'status': 'verified', 'post_health': True, 'key': key},
             'discovery': {'status': 'partial', 'sources': [], 'searches': [
                 {'sha256': 'a' * 64, 'coverage': 'partial_backfill_or_window', 'stream': 'PCR-001', 'lane': 'recent'}],
                 'methods_watch': {'status': 'not_due', 'next_due': 1},
                 'unavailable': {'sources': 0, 'searches': 0, 'methods_watch': 0}, 'measurement_files_opened': 0}}
    atomic(v3 / 'cycles/152.json', cycle)
    import json
    with closing(sqlite3.connect(v3 / 'programme.sqlite3')) as db, db:
        db.execute("INSERT INTO cycles(id,started,finished,trigger,receipt) VALUES(152,2,5,'commissioning',?)", (json.dumps(cycle),))
    disposition = {'schema_version': 1, 'decision': 'approve_one_diagnostic_commissioning', 'authorized_by': 'Luke',
                   'new_revision': preparation.RECOVERY_REVISION, 'new_runtime': str(v3),
                   'new_config_sha256': digest(v3 / 'config.json'), 'old_runtime': str(v2),
                   'old_revision': preparation.OLD_REVISION, 'old_config_sha256': digest(v2 / 'config.json'),
                   'old_pause_settings_sha256': key_for(previous['old_pause_settings']),
                   'preparation_sha256': digest(v3 / 'preparation.json'),
                   'attestation': 'SYNTHETIC FIXTURE ONLY; no owner permission inferred.'}
    failed = {'status': 'failed_paused', 'source_revision': preparation.RECOVERY_REVISION,
              'preparation_sha256': digest(v3 / 'preparation.json'), 'disposition': disposition,
              'disposition_sha256': key_for(disposition), 'original_hold': previous['old_pause_settings'],
              'attempts_before': 102, 'cycle': cycle, 'model_calls': 0, 'additional_spend_gbp': 0,
              'selected_job': {'spec': spec, 'key': key, 'spec_sha256': key_for(spec),
                               'selected_utc': '1970-01-01T00:00:02.500000+00:00'},
              'stop_attempts': [{'stage': 'complete', 'quiescent': True, 'schedule_absent': True}]}
    atomic(v3 / 'commissioning.json', failed)
    f.retained_v2=v2;f.old=v3;f.new=v3.with_name('recovered');f.old_marker=(v3 / 'commissioning.json').read_bytes()
    return f


def recover(f, mutate=True):
    return preparation.prepare(f.old, f.new, f.source, REVISION, mutate=mutate, recovery=True)


def test_recovery_plan_has_no_mutation_or_new_attempt(stopped):
    f = stopped
    result=recover(f, False)
    assert result['status']=='plan_only' and not f.new.exists()
    assert result['recovery']['kind']=='provider_partial_recovery_v1'
    assert result['old_pause_settings']['pause_reason']=='commissioning_failed'
    assert result['recovery']['retained_v2']['pause_settings']['pause_reason']=='postflight_health'
    assert (f.old/'commissioning.json').read_bytes()==f.old_marker


def test_recovery_preserves_all_custody_and_failed_history_separately(stopped):
    f=stopped
    before={str(p):digest(p) for p in f.old.rglob('*') if p.is_file()}
    result=recover(f)
    assert result['jobs']['states']=={'queued':1,'verified':103} and result['jobs']['attempts']==103
    assert result['new_attempts']==0 and result['model_calls']==0
    assert settings(f.old)==settings(f.new)==result['old_pause_settings']
    assert settings(f.retained_v2)['pause_reason']=='postflight_health'
    assert settings(f.predecessor)['pause_reason']=='operator_pause'
    assert not (f.new/'commissioning.json').exists()
    assert blocked_reason(f.new)=='commissioning_not_started'
    for relative,expected in result['recovery']['source_files_sha256'].items():
        assert digest(f.new/result['recovery']['history_directory']/relative)==expected==digest(f.old/relative)
    assert (f.old/'commissioning.json').read_bytes()==f.old_marker
    assert all(digest(Path(p))==h for p,h in before.items())
    assert f.state['bootout_calls']==1  # Only the initial synthetic v2 preparation.
    for name,entry in result['databases'].items():
        with closing(preparation.custody.readonly(f.new/name)) as db:
            assert preparation.custody.logical_digest(db)==entry['logical_sha256']
    with closing(preparation.custody.readonly(f.new/'programme.sqlite3')) as db:
        assert db.execute('SELECT cursor,next_due FROM searches').fetchone()==('continued',99)
        assert db.execute('SELECT cursor FROM search_windows').fetchone()==('retained',)
    with pytest.raises(ValueError,match='fresh separate'):recover(f)


@pytest.mark.parametrize('reason',['operator_pause','postflight_health','preflight_health','process_group_cleanup_failed'])
def test_recovery_never_disposes_of_true_holds(stopped,reason):
    with closing(ledger.connect(stopped.old)) as db:ledger.setting(db,'pause_reason',reason)
    with pytest.raises(ValueError,match='health or operator'):recover(stopped)
    assert not stopped.new.exists()


@pytest.mark.parametrize('change',['failure_class','selected_spec','postflight','stop','disposition'])
def test_recovery_rejects_changed_or_unaccounted_history(stopped,change):
    p=stopped.old/'commissioning.json';d=read(p)
    if change=='failure_class':d['failure_class']='KeyboardInterrupt'
    elif change=='selected_spec':d['selected_job']['spec']['priority']=-1
    elif change=='postflight':d['cycle']['worker']['post_health']=False
    elif change=='stop':d['stop_attempts'][0]['quiescent']=False
    else:d['disposition']['new_revision']='c'*40;d['disposition_sha256']=key_for(d['disposition'])
    atomic(p,d)
    with pytest.raises(ValueError):recover(stopped)
    assert not stopped.new.exists()


def test_recovery_rejects_additional_attempt(stopped):
    with closing(sqlite3.connect(stopped.old/'jobs.sqlite3')) as db,db:
        db.execute("INSERT INTO attempts(job_key,started,ended,outcome) VALUES('foreign',8,9,'failed')")
    with pytest.raises(ValueError,match='attempt or job membership'):recover(stopped)
    assert not stopped.new.exists()


def test_recovery_rejects_changed_retained_v2(stopped):
    with closing(ledger.connect(stopped.retained_v2)) as db:ledger.setting(db,'pause_reason','operator_pause')
    with pytest.raises(ValueError,match='retained v2 ledger'):recover(stopped)
    assert not stopped.new.exists()


def test_recovery_rejects_other_source_and_default_mode(stopped):
    with pytest.raises(ValueError,match='reviewed v2'):run(stopped)
    cfg=read(stopped.old/'config.json');cfg['source_revision']='c'*40;atomic(stopped.old/'config.json',cfg)
    with pytest.raises(ValueError,match='reviewed v3'):recover(stopped)
    assert not stopped.new.exists()


def test_recovery_partial_clone_is_held_and_cannot_overwrite(stopped):
    f=stopped;clone=preparation.custody.clone_database
    def fail_second(old,new,expected):
        if old.name=='programme.sqlite3':raise OSError('fixture second clone failure')
        return clone(old,new,expected)
    with patch.object(preparation.custody,'clone_database',side_effect=fail_second):
        with pytest.raises(OSError):recover(f)
    assert settings(f.new)['released']=='1' and settings(f.new)['pause_reason']=='commissioning_failed'
    assert read(f.new/'preparation.json')['status']=='preparation_incomplete'
    assert blocked_reason(f.new)=='commissioning_not_started' and not(f.new/'commissioning.json').exists()
    assert (f.old/'commissioning.json').read_bytes()==f.old_marker
    with pytest.raises(ValueError,match='fresh separate'):recover(f)


def test_prepared_recovery_validates_and_commissions_only_a_new_metadata_attempt(stopped):
    f=stopped;prep=recover(f)
    disposition={'schema_version':1,'decision':commissioning.DECISION,'authorized_by':'Luke',
                 'preparation_sha256':digest(f.new/'preparation.json'),
                 'old_runtime':str(f.old),'old_revision':prep['old_revision'],
                 'old_config_sha256':prep['old_config_sha256'],
                 'old_pause_settings_sha256':key_for(prep['old_pause_settings']),
                 'new_runtime':str(f.new),'new_revision':REVISION,'new_config_sha256':prep['new_config_sha256'],
                 'attestation':'SYNTHETIC FIXTURE: standing routine recovery plus source-bound engineering review, not fresh per-run permission.'}
    checked,cfg,attempts=commissioning.validate(f.new,disposition)
    assert checked==prep and cfg['source_revision']==REVISION and attempts==103
    old_selected=read(f.old/'commissioning.json')['selected_job']['key']
    def synthetic_cycle(root,fd,**kwargs):
        with closing(ledger.connect(root)) as db:
            expected=commissioning.metadata_claim_only(root,db)
            row=ledger.claim(db,expected_key=expected)
            assert row['key']!=old_selected
            atomic(root/'results'/(row['key']+'.json'),{'verified':True,'fixture_only':True})
            ledger.finish(db,row['key'],'verified',output_hash=digest(root/'results'/(row['key']+'.json')))
        cycle=read(f.old/'cycles/152.json')
        cycle.update(source_revision=REVISION,cycle_id=153)
        cycle['worker']={'key':row['key'],'status':'verified','post_health':True}
        return cycle
    with patch.object(runner,'resume',side_effect=REAL_RESUME),patch.object(standing,'_cycle_locked',side_effect=synthetic_cycle):
        result=commissioning.commission(f.new,disposition)
    assert result['status']=='accepted_paused' and settings(f.new)['paused']=='1'
    assert result['selected_job']['key']!=old_selected
    with closing(preparation.custody.readonly(f.new/'jobs.sqlite3')) as db:
        assert db.execute('SELECT count(*) FROM attempts').fetchone()[0]==104
        assert db.execute('SELECT attempts FROM jobs WHERE key=?',(old_selected,)).fetchone()[0]==1
    assert (f.old/'commissioning.json').read_bytes()==f.old_marker
    assert settings(f.retained_v2)['pause_reason']=='postflight_health'
    assert settings(f.predecessor)['pause_reason']=='operator_pause'
