#!/usr/bin/env python3
"""Read-only export of allowlisted operational fields; no acquisition payloads."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import plistlib
import re
import sqlite3
import subprocess


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean(value):
    if isinstance(value, dict): return {k:clean(v) for k,v in value.items()}
    if isinstance(value, list): return [clean(v) for v in value]
    if isinstance(value, str): return value.replace(str(Path.home()), '$HOME')
    return value


def write(folder, name, value):
    (folder / name).write_text(json.dumps(clean(value), indent=2, sort_keys=True) + '\n')


def registration(label):
    text = subprocess.run(['launchctl','print',f'gui/{__import__("os").getuid()}/{label}'],capture_output=True,text=True,timeout=10)
    fields = {}
    for field in ('state','runs','last exit code','run interval','active count','pid'):
        found=re.search(r'(?m)^\s*'+re.escape(field)+r' = (.+)$',text.stdout)
        if found: fields[field]=found.group(1)
    return {'label':label,'command_exit_code':text.returncode,'observed_fields':fields}


def export(root, output):
    output.mkdir(parents=True,exist_ok=True)
    cfg=read(root/'config.json')
    state=json.loads(subprocess.run([str(root/'control'),'status'],check=True,capture_output=True,text=True,timeout=20).stdout)
    write(output,'runtime-status.json',state)
    write(output,'runtime-identity.json',{
        'observed_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'root':str(root),'installed_revision':cfg['source_revision'],'config_sha256':sha(root/'config.json'),
        'snapshot_sha256':cfg['snapshot_sha256'],'python_sha256':cfg['python_sha256'],
        'requirements_sha256':cfg['requirements_sha256'],'packages':cfg['packages'],
        'python_version':cfg['python_version'],'platform':cfg['platform'],'threads':cfg['threads'],
        'snapshot_currently_matches':cfg['snapshot_sha256']=={str(p.relative_to(root/'snapshot')):sha(p) for p in (root/'snapshot').rglob('*') if p.is_file() and '__pycache__' not in p.parts},
        'predecessor_sha256':sha(root/'predecessor.json')})
    with sqlite3.connect((root/'programme.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        write(output,'source-retrievals.json',[dict(r) for r in db.execute('SELECT source_key,source_id,stream,url,observed,sha256,bytes,status,reason,semantic_hash FROM retrievals ORDER BY id')])
        write(output,'discovery-state.json',{'sources':[dict(r) for r in db.execute('SELECT key,stream,kind,identifier,source_id,question,state,blocker,next_action,fingerprint,last_checked,next_due,job_key FROM sources ORDER BY stream,priority,key')],
             'searches':[dict(r) for r in db.execute('SELECT * FROM searches ORDER BY stream,lane')],
             'faults':[dict(r) for r in db.execute('SELECT * FROM faults ORDER BY id')]})
        write(output,'cycles.json',[json.loads(r[0]) for r in db.execute('SELECT receipt FROM cycles WHERE receipt IS NOT NULL ORDER BY id')])
    with sqlite3.connect((root/'jobs.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        write(output,'attempts.json',[dict(r) for r in db.execute('SELECT * FROM attempts ORDER BY id')])
    results=[]
    for p in sorted((root/'results').glob('*.json')):
        r=read(p)
        # Existing finite worker may hold scientific aggregate results; keep this
        # exporter limited to metadata qualifications and explicit aggregate flags.
        results.append({'job_key':p.stem,'sha256':sha(p),'classification':r.get('classification'),
                        'verified':r.get('verified'),'kind':r.get('kind'),
                        'source_metadata':r.get('source_metadata'),
                        'verification':r.get('verification'),'evidence_decision':r.get('evidence_decision')})
    write(output,'qualification-results.json',results)
    locks=[]
    for p in sorted((root/'admissions').glob('*.json')):
        r=read(p)
        locks.append({'scientific_key':r['scientific_key'],'manifest_sha256':sha(p),'locked_at':r['locked_at'],
                      'assignment_type':r['assignment_type'],'protocol_version':r['protocol_version'],
                      'protocol_sha256':r['protocol_sha256'],'question_id':r['question_id'],'stream':r['stream'],
                      'inputs':r['inputs'],'analysis_plan':r['analysis_plan']})
    write(output,'assignment-locks.json',locks)
    for source,dest in [('discovery/latest.json','discovery-cycle.json'),('methods-watch/latest.json','methods-watch.json'),
                        ('model-status.json','model-status.json'),('cutover.json','cutover.json'),
                        ('health/latest-pre.json','health-pre.json'),('health/latest-post.json','health-post.json'),
                        ('health/latest-cycle.json','health-cycle.json')]:
        if (root/source).is_file(): write(output,dest,read(root/source))
    old=Path(cfg['predecessor'])
    write(output,'predecessor-status.json',json.loads(subprocess.run([str(old/'control'),'status'],check=True,capture_output=True,text=True,timeout=20).stdout))
    write(output,'schedule-state.json',{'observed_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
          'predecessor':registration('uk.lukeroyle.pdac.phase2'),'successor':registration('uk.lukeroyle.pdac.standing.v1')})
    return {'files_written':len(list(output.glob('*.json'))),'results':len(results),'installed_revision':cfg['source_revision']}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();print(json.dumps(export(a.root.resolve(),a.output.resolve()),indent=2))
