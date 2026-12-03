"""Bounded offline synthetic validation; no clinical inputs or runtime access."""
from __future__ import annotations
import datetime
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import resource
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
BASE = 'a5d5281c7641055ff3c78546e6557311893dccdf'
APPROVED = '/Users/lukesmacminim41/Research/environments/phase1/bin/python'
THREADS = ['BLIS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS',
           'OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS']
PINNED = {'jsonschema':'4.26.0','mpmath':'1.3.0','pytest':'9.2.0'}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    if platform.python_version() != '3.13.15' or Path(sys.executable).resolve() != Path(APPROVED).resolve():
        raise RuntimeError('Use the existing approved Phase 1 Python 3.13.15')
    for name, version in PINNED.items():
        if importlib.metadata.version(name) != version:
            raise RuntimeError('Dependency version differs: '+name)
    locked = dict(line.split('==',1) for line in (HERE/'environment-lock.txt').read_text().splitlines() if line and not line.startswith('#'))
    observed = {d.metadata['Name']:d.version for d in importlib.metadata.distributions()}
    if observed != locked:
        raise RuntimeError('Full approved environment lock differs from installed distributions')
    if shutil.disk_usage(HERE).free < 30_000_000_000:
        raise RuntimeError('Preserved 30 GB free-space floor')
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
    env.update({name:'1' for name in THREADS})
    immutable = [p for p in HERE.rglob('*') if p.is_file() and (p.suffix == '.py' or p.name in {'eligibility.schema.json','synthetic-fixtures.json','requirements-validation.txt','environment-lock.txt','README.md','public-methods.md','prior-knowledge.md','provenance-access.json','governance.md','eligibility-dictionary.md'})]
    before_hashes = {str(p):sha(p) for p in immutable}
    commands = [
        [sys.executable,'-B','-m','pytest','research/PCR-006/tests','-q','-p','no:cacheprovider'],
        [sys.executable,'-B','research/PCR-006/analysis.py','--synthetic'],
        [sys.executable,'-B','research/PCR-006/independent_verifier.py','--write-report','--verify-primary'],
    ]
    receipts = []
    for command in commands:
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        start = time.monotonic()
        result = subprocess.run(command,cwd=REPO,env=env,capture_output=True,timeout=180)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        elapsed = time.monotonic()-start
        output = result.stdout+result.stderr
        receipt = {'command':command,'returncode':result.returncode,
            'wall_seconds':elapsed,'child_cpu_seconds':(after.ru_utime+after.ru_stime)-(before.ru_utime+before.ru_stime),
            'session_child_peak_rss_bytes':int(after.ru_maxrss if sys.platform=='darwin' else after.ru_maxrss*1024),
            'output_sha256':hashlib.sha256(output).hexdigest(),'output_bytes':len(output)}
        if '-m' in command:
            receipt['pytest_output'] = output.decode()
        elif '--synthetic' in command and result.returncode==0:
            (HERE/'synthetic-result.json').write_bytes(result.stdout)
        receipts.append(receipt)
        print(json.dumps(receipt),flush=True)
        if result.returncode or receipt['session_child_peak_rss_bytes']>1_000_000_000:
            raise RuntimeError('Synthetic validation failed or memory ceiling exceeded')
    if {str(p):sha(p) for p in immutable} != before_hashes:
        raise RuntimeError('Implementation changed during validation; discard this validation pass')
    # Validate preservation of every tracked baseline file other than additive registry.
    names = subprocess.check_output(['git','ls-tree','-r','--name-only',BASE],cwd=REPO,text=True).splitlines()
    registry_before = subprocess.check_output(['git','show',f'{BASE}:research/README.md'],cwd=REPO)
    registry_after = (REPO/'research/README.md').read_bytes()
    if not registry_after.startswith(registry_before) or b'[PCR-006](PCR-006/README.md)' not in registry_after[len(registry_before):]:
        raise RuntimeError('Registry must preserve every original byte and append PCR-006 reservation')
    changed = []
    for name in names:
        if name == 'research/README.md': continue
        old = subprocess.check_output(['git','show',f'{BASE}:{name}'],cwd=REPO)
        if (REPO/name).read_bytes()!=old: changed.append(name)
    if changed: raise RuntimeError('Out-of-scope changes: '+str(changed))
    gate = subprocess.run([sys.executable,'-B','research/PCR-006/analysis.py'],cwd=REPO,env=env,capture_output=True)
    if gate.returncode == 0: raise RuntimeError('Default clinical entrypoint did not refuse')
    environment={'observed_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
      'python':sys.executable,'python_version':platform.python_version(),'python_binary_sha256':sha(Path(sys.executable).resolve()),
      'platform':platform.platform(),'packages':sorted((d.metadata['Name'],d.version) for d in importlib.metadata.distributions()),
      'thread_limits':{name:'1' for name in THREADS},'randomness':'none','new_dependencies_installed':False,
      'base_revision':BASE,'working_revision':subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),
      'working_revision_caveat':'See file hashes: validation may include uncommitted preparation changes',
      'free_space_bytes':shutil.disk_usage(HERE).free}
    (HERE/'environment.json').write_text(json.dumps(environment,indent=2)+'\n')
    hashes={str(p.relative_to(REPO)):sha(p) for p in sorted(HERE.rglob('*')) if p.is_file() and p.suffix in {'.py','.json','.txt','.md','.csv'} and p.name not in {'environment.json','validation-evidence.json','independent-verification.json','precision.json','synthetic-result.json','validation.md','methods-review.md','independent-review.md','independent-review.json','completion.json'}}
    output={'status':'pass','classification':'synthetic_only_not_clinical_execution','base_revision':BASE,
       'commands':receipts,'file_hashes':hashes,'default_execution_refused':True,
       'baseline_tracked_files_verified_unchanged_except_additive_registry':len(names)-1,
       'operational_state_mutations':0,'new_autonomous_allowance':False,
       'resource_interpretation':'RSS is maximum across child processes in this validation session, not per-command isolated RSS; one sequential command at a time. No live worker health claim.',
       'protocol_tree_bytes':sum(p.stat().st_size for p in HERE.rglob('*') if p.is_file())}
    if output['protocol_tree_bytes']>250_000_000: raise RuntimeError('Preparation exceeds runtime-size budget')
    (HERE/'validation-evidence.json').write_text(json.dumps(output,indent=2)+'\n')
    print(json.dumps({'status':'pass','preserved_baseline_files':len(names)-1}),flush=True)

if __name__=='__main__': main()
