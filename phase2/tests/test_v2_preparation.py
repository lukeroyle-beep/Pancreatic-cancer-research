"""Paused v2 custody preparation, with disposable ledgers and fake launchd only."""
from contextlib import closing, nullcontext
import importlib.util
from pathlib import Path
import plistlib
import sqlite3
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from pdac import discovery, ledger, runner, standing
from pdac.commissioning import blocked_reason
from pdac.common import atomic, digest, key_for, read

SCRIPT = Path(__file__).resolve().parents[2] / 'research/phase2/prepare_v2_successor.py'
SPEC = importlib.util.spec_from_file_location('v2_preparation_fixture', SCRIPT)
preparation = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preparation)
REVISION = 'b' * 40


def settings(root):
    with closing(preparation.custody.readonly(root / 'jobs.sqlite3')) as db:
        return dict(db.execute('SELECT key,value FROM settings'))


def original(root):
    root.mkdir()
    (root / 'snapshot').mkdir()
    (root / 'snapshot/control.py').write_text('# original fixture\n')
    (root / 'dispatcher.lock').touch()
    (root / 'results').mkdir()
    config = {'source_revision': 'original-fixture',
              'snapshot_sha256': {'control.py': digest(root / 'snapshot/control.py')}}
    atomic(root / 'config.json', config)
    with closing(ledger.connect(root)) as db:
        for name, value in {'paused': '1', 'pause_reason': 'operator_pause', 'released': '1'}.items():
            ledger.setting(db, name, value)
        spec = {'stream': 'PCR-005', 'protocol': 'retained-rna', 'priority': 0,
                'action': 'rna', 'input_sha256': 'a' * 64}
        key = ledger.add(db, spec)
        result = root / 'results' / (key + '.json')
        atomic(result, {'verified': True, 'fixture': True})
        ledger.finish(db, key, 'verified', output_hash=digest(result))
        with db:
            db.execute('UPDATE jobs SET attempts=1')
            db.execute("INSERT INTO attempts(job_key,started,ended,outcome,elapsed) VALUES(?,1,2,'verified',1)", (key,))
    return {'root': str(root), 'source_revision': config['source_revision'],
            'config_sha256': digest(root / 'config.json'), 'jobs': standing.predecessor_jobs(root),
            'import_kind': 'read_only_history_no_job_rows'}


@pytest.fixture
def fixture(tmp_path):
    old, new, source, predecessor = [tmp_path / name for name in ('old', 'new', 'source', 'original')]
    history = original(predecessor)
    old.mkdir()
    source.mkdir()
    for name in ('admissions', 'results', 'logs', 'inputs', 'submissions'):
        (old / name).mkdir()
    for name in ('cycle.lock', 'dispatcher.lock', 'admissions/.lock'):
        (old / name).touch()
    (old / 'logs/retained.log').write_text('invented fixture\n')
    (old / 'inputs/retained.blob').write_bytes(b'input fixture')
    atomic(old / 'submissions/first.json', {'synthetic': 'retained raw submission'})
    atomic(old / 'model-status.json', {'state': 'paused_fixture', 'model_calls': 0})
    atomic(old / 'pause-release.json', {'attestation': 'retained fixture release'})
    atomic(old / 'predecessor.json', history)
    config = {'source_revision': preparation.OLD_REVISION, 'predecessor': str(predecessor),
              'mode': 'real', 'successor': 'standing-v1', 'snapshot_sha256': {},
              'predecessor_sha256': digest(old / 'predecessor.json')}
    atomic(old / 'config.json', config)
    with closing(ledger.connect(old)) as db:
        for name, value in {'paused': '1', 'pause_reason': 'postflight_health', 'released': '1', 'pilot_verified': '0'}.items():
            ledger.setting(db, name, value)
        for index in range(103):
            scientific_key = key_for({'synthetic_qualification': index})
            manifest = {'scientific_key': scientific_key, 'fixture': True}
            atomic(old / 'admissions' / (scientific_key + '.json'), manifest)
            spec = {'action': 'source_qualification_v1', 'scientific_key': scientific_key,
                    'manifest_sha256': key_for(manifest), 'stream': 'PCR-002',
                    'protocol': 'source-qualification-v1:fixture', 'priority': 1, 'input_sha256': 'b' * 64}
            key = ledger.add(db, spec)
            if index < 102:
                result = old / 'results' / (key + '.json')
                atomic(result, {'verified': True, 'fixture_index': index})
                ledger.finish(db, key, 'verified', output_hash=digest(result))
                with db:
                    db.execute('UPDATE jobs SET attempts=1 WHERE key=?', (key,))
                    db.execute("INSERT INTO attempts(job_key,started,ended,outcome,elapsed) VALUES(?,1,2,'verified',1)", (key,))
    with closing(discovery.connect(old)) as db, db:
        db.execute("INSERT INTO settings VALUES('next_discovery','99')")
        db.execute("INSERT INTO searches(key,stream,cursor,next_due,coverage,lane) VALUES('PCR-002:recent','PCR-002','continued',99,'partial','recent')")
        db.execute("INSERT INTO search_windows(key,cursor) VALUES('window','retained')")
        db.execute("INSERT INTO search_pages(window_key,request_cursor,response_sha) VALUES('window','continued','fixture')")
        db.execute("INSERT INTO cycles(started,finished,trigger,receipt) VALUES(1,2,'scheduled','{}')")
    schedule = tmp_path / 'standing.plist'
    args = [str(old / 'control'), 'scheduled-cycle']
    schedule.write_bytes(plistlib.dumps({'Label': standing.LABEL, 'ProgramArguments': args}))
    state = {'standing': 'owned', 'original': 'absent', 'bootout_calls': 0}

    def launch_state(label, requested):
        return state['standing'] if label == standing.LABEL else state['original']

    def bootout(command, **kwargs):
        assert command[:2] == ['launchctl', 'bootout']
        state['bootout_calls'] += 1
        state['standing'] = 'absent'
        return SimpleNamespace(returncode=0)

    def initialize(fresh, requested_source, mode, previous):
        assert (requested_source, mode, previous) == (source, 'real', predecessor)
        fresh.mkdir(exist_ok=False)
        atomic(fresh / 'config.json', dict(config, source_revision=REVISION))
        atomic(fresh / 'predecessor.json', history)
        atomic(fresh / 'model-status.json', {'state': 'paused_fixture', 'model_calls': 0})
        with closing(ledger.connect(fresh)) as db:
            ledger.setting(db, 'paused', '1')
            ledger.setting(db, 'pause_reason', 'usage_pause_until_explicit_release')
            ledger.setting(db, 'released', '0')
        with closing(discovery.connect(fresh)):
            pass

    with patch.object(preparation, 'source_identity', return_value=REVISION), \
            patch.object(runner, 'verify_snapshot', side_effect=lambda root, **_: read(root / 'config.json')), \
            patch.object(runner, 'initialize', side_effect=initialize), \
            patch.object(standing, 'lifecycle_lock', return_value=nullcontext()), \
            patch.object(standing, 'schedule_path', side_effect=lambda label: schedule if label == standing.LABEL else tmp_path / 'original.plist'), \
            patch.object(standing, 'launch_state', side_effect=launch_state), \
            patch.object(preparation.subprocess, 'run', side_effect=bootout), \
            patch.object(runner, 'resume', side_effect=AssertionError('must not resume')), \
            patch.object(runner, 'dispatch', side_effect=AssertionError('must not dispatch')), \
            patch.object(standing, 'install', side_effect=AssertionError('must not install')), \
            patch.object(standing, 'rollback', side_effect=AssertionError('must not resume predecessor')), \
            patch.object(preparation.custody, 'reset_discovery', side_effect=AssertionError('must not reset cursors')):
        yield SimpleNamespace(old=old, new=new, source=source, predecessor=predecessor, schedule=schedule, state=state)


def run(f, mutate=True):
    return preparation.prepare(f.old, f.new, f.source, REVISION, mutate)


def test_default_plan_is_read_only(fixture):
    f = fixture
    hashes = {str(p): digest(p) for p in f.old.rglob('*') if p.is_file()}
    result = run(f, False)
    assert result['status'] == 'plan_only' and not f.new.exists()
    assert f.state['bootout_calls'] == 0 and f.schedule.exists()
    assert hashes == {str(p): digest(p) for p in f.old.rglob('*') if p.is_file()}


def test_prepares_exact_custody_with_health_and_operator_holds(fixture):
    f = fixture
    result = run(f)
    assert result['status'] == 'prepared_paused' and not result['commissioning_authorized']
    assert result['jobs']['states'] == {'queued': 1, 'verified': 102}
    assert result['jobs']['attempts'] == 102 and result['new_attempts'] == result['model_calls'] == 0
    assert settings(f.old) == settings(f.new) == result['old_pause_settings']
    assert settings(f.predecessor)['pause_reason'] == 'operator_pause'
    assert f.state['bootout_calls'] == 1 and f.state['standing'] == 'absent' and not f.schedule.exists()
    assert preparation.custody.tree_manifest(f.old) == preparation.custody.tree_manifest(f.new)
    assert read(f.new / 'preparation.json') == result
    for name, entry in result['databases'].items():
        with closing(preparation.custody.readonly(f.new / name)) as db:
            assert preparation.custody.logical_digest(db) == entry['logical_sha256']
    with closing(preparation.custody.readonly(f.new / 'programme.sqlite3')) as db:
        assert db.execute('SELECT cursor,next_due FROM searches').fetchone() == ('continued', 99)
        assert db.execute('SELECT cursor FROM search_windows').fetchone() == ('retained',)
        assert db.execute('SELECT count(*) FROM search_pages').fetchone()[0] == 1
        assert db.execute("SELECT value FROM settings WHERE key='next_discovery'").fetchone()[0] == '99'


@pytest.mark.parametrize('state', ['unknown', 'foreign'])
def test_rejects_unowned_consumer(fixture, state):
    fixture.state['standing'] = state
    with pytest.raises(ValueError, match='unknown or foreign'):
        run(fixture)
    assert not fixture.new.exists() and fixture.state['bootout_calls'] == 0


def test_rejects_original_schedule(fixture):
    fixture.state['original'] = 'owned'
    with pytest.raises(ValueError, match='original predecessor schedule'):
        run(fixture)
    assert fixture.state['bootout_calls'] == 0


def test_refuses_active_cycle_even_in_default_plan(fixture):
    with preparation.existing_lock(fixture.old / 'cycle.lock'):
        with pytest.raises(ValueError, match='active consumer'):
            run(fixture, False)
    assert not fixture.new.exists()


def test_refuses_active_original_dispatcher_before_quiescence(fixture):
    with preparation.existing_lock(fixture.predecessor / 'dispatcher.lock'):
        with pytest.raises(ValueError, match='active consumer'):
            run(fixture)
    assert fixture.state['bootout_calls'] == 0 and fixture.schedule.exists()


@pytest.mark.parametrize(('root_name', 'sql', 'message'), [
    ('old', "UPDATE settings SET value='operator_pause' WHERE key='pause_reason'", 'exact postflight'),
    ('predecessor', "UPDATE settings SET value='0' WHERE key='paused'", 'operator pause'),
    ('old', 'UPDATE attempts SET ended=NULL WHERE id=1', 'unreconciled attempt'),
    ('old', "UPDATE jobs SET output_hash='changed' WHERE state='verified'", 'verified output'),
    ('predecessor', "UPDATE jobs SET spec=replace(spec,'retained-rna','changed-rna')", 'specification custody'),
])
def test_rejects_changed_custody(fixture, root_name, sql, message):
    with closing(sqlite3.connect(getattr(fixture, root_name) / 'jobs.sqlite3')) as db, db:
        db.execute(sql)
    with pytest.raises(ValueError, match=message):
        run(fixture)
    assert fixture.state['bootout_calls'] == 0 and not fixture.new.exists()


def test_rejects_changed_source_revision(fixture):
    config = read(fixture.old / 'config.json')
    atomic(fixture.old / 'config.json', dict(config, source_revision='changed'))
    with pytest.raises(ValueError, match='reviewed v2'):
        run(fixture)
    assert fixture.state['bootout_calls'] == 0


def test_refuses_existing_or_symlink_target(fixture):
    fixture.new.symlink_to(fixture.old, target_is_directory=True)
    with pytest.raises(ValueError, match='symlink'):
        run(fixture)
    fixture.new.unlink()
    fixture.new.mkdir()
    with pytest.raises(ValueError, match='fresh separate'):
        run(fixture)
    assert fixture.state['bootout_calls'] == 0


def test_bootout_failure_keeps_old_pause_and_plist(fixture):
    with patch.object(preparation.subprocess, 'run', side_effect=OSError('fixture bootout failure')):
        with pytest.raises(OSError):
            run(fixture)
    assert not fixture.new.exists() and fixture.schedule.exists()
    assert settings(fixture.old)['pause_reason'] == 'postflight_health'


@pytest.mark.parametrize('stage', ['copy_evidence', 'clone_database'])
def test_copy_or_backup_failure_leaves_both_paused_and_retry_refused(fixture, stage):
    f = fixture
    before = settings(f.old)
    with patch.object(preparation.custody, stage, side_effect=OSError('fixture failure')):
        with pytest.raises(OSError):
            run(f)
    assert f.new.exists() and settings(f.new)['paused'] == '1'
    assert settings(f.old) == before and settings(f.predecessor)['pause_reason'] == 'operator_pause'
    assert f.state['standing'] == 'absent' and not f.schedule.exists()
    assert read(f.new / 'preparation.json')['status'] == 'preparation_incomplete'
    assert blocked_reason(f.new) == 'commissioning_not_started'
    with pytest.raises(ValueError, match='fresh separate'):
        run(f)
    assert f.state['bootout_calls'] == 1


def test_partial_backup_with_inherited_release_remains_durably_held(fixture):
    f = fixture
    clone = preparation.custody.clone_database
    def fail_programme(old, new, expected):
        if old.name == 'programme.sqlite3':
            raise OSError('fixture second backup fails')
        return clone(old, new, expected)
    with patch.object(preparation.custody, 'clone_database', side_effect=fail_programme):
        with pytest.raises(OSError):
            run(f)
    assert settings(f.new)['released'] == '1'
    assert settings(f.new)['pause_reason'] == 'postflight_health'
    assert blocked_reason(f.new) == 'commissioning_not_started'
    with pytest.raises(ValueError, match='fresh separate'):
        run(f)


def test_new_source_identity_requires_exact_clean_commit(tmp_path):
    with patch.object(preparation.subprocess, 'run', side_effect=[SimpleNamespace(stdout=REVISION), SimpleNamespace(stdout='')]):
        assert preparation.source_identity(tmp_path, REVISION) == REVISION
    for actual, dirty in [('c' * 40, ''), (REVISION, ' M pdac/runner.py'), (preparation.OLD_REVISION, '')]:
        with patch.object(preparation.subprocess, 'run', side_effect=[SimpleNamespace(stdout=actual), SimpleNamespace(stdout=dirty)]):
            with pytest.raises(ValueError, match='clean and match'):
                preparation.source_identity(tmp_path, REVISION)
    with pytest.raises(ValueError, match='exact commit'):
        preparation.source_identity(tmp_path, 'HEAD')
