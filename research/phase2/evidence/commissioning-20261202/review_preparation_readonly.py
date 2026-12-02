from pathlib import Path
from hashlib import sha256
from contextlib import closing
from datetime import datetime,timezone
import json,sqlite3,tempfile,shutil,subprocess,os,re
B=Path('/private/tmp/pdac-live-release-20261202'); S=Path('/private/tmp/pdac-evidence-milestone-20261202')
R=Path('/Users/lukesmacminim41/Documents/ChatGPT/Pancreatic Cancer Research/runtime');old=R/'pdac-standing-v2';new=R/'pdac-standing-v3';original=R/'pdac'
def digest(p):return sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text())
def logical(db):return sha256(('\n'.join(db.iterdump())+'\n').encode()).hexdigest()
prep=read(new/'preparation.json');assert prep==read(B/'preparation-execution.json')
assert prep['status']=='prepared_paused' and prep['new_revision']=='571c8975be95801bdab2b27b7d1e8f82a7ce2bea'
assert prep['commissioning_authorized'] is False and prep['new_attempts']==prep['model_calls']==0
assert not(new/'commissioning.json').exists()
configs={}
for root in [old,new,original]:
 cfg=read(root/'config.json');configs[root.name]=cfg
 assert all(not(root/'snapshot'/p).is_symlink() and digest(root/'snapshot'/p)==h for p,h in cfg['snapshot_sha256'].items())
 if root==new:
  for p,h in cfg['snapshot_sha256'].items():
   source=S/'phase2'/p
   if p=='pcr005-protocol.md': source=S/'research/phase2/pcr005-protocol.md'
   elif p=='historical_verify_archived_table.py': source=S/'research/PCR-005/verify_archived_table.py'
   assert digest(source)==h,p
assert digest(old/'config.json')==prep['old_config_sha256'] and digest(new/'config.json')==prep['new_config_sha256']
assert digest(original/'config.json')==prep['predecessor_config_sha256']
assert digest(new/'predecessor.json')==digest(old/'predecessor.json')==prep['original_custody']['history_sha256']
paths=[r/n for r in [old,new] for n in ['jobs.sqlite3','programme.sqlite3']]+[original/'jobs.sqlite3']
candidates=[q for p in paths for q in [p,Path(str(p)+'-wal')]]
def live_hashes():return {str(p):digest(p) for p in candidates if p.exists()}
initial=live_hashes(); databases={};summaries={}
with tempfile.TemporaryDirectory(prefix='pdac-preparation-review-') as temporary:
 for p in paths:
  target=Path(temporary)/p.parent.name/p.name;target.parent.mkdir(exist_ok=True)
  shutil.copyfile(p,target)
  wal=Path(str(p)+'-wal')
  if wal.exists():shutil.copyfile(wal,Path(str(target)+'-wal'))
  assert live_hashes()==initial
  with closing(sqlite3.connect(target.as_uri()+'?mode=ro',uri=True)) as db:
   db.execute('PRAGMA query_only=ON');assert db.execute('PRAGMA quick_check').fetchone()==('ok',)
   checksum=logical(db);databases[p.parent.name+'/'+p.name]=checksum
   if p.parent in [old,new]:assert checksum==prep['databases'][p.name]['logical_sha256']
   else:assert checksum==prep['original_custody']['jobs_logical_sha256']
   if p.name=='jobs.sqlite3':
    state=dict(db.execute('SELECT key,value FROM settings'))
    expected=prep['predecessor_pause_settings'] if p.parent==original else prep['old_pause_settings']
    assert state==expected
    assert not db.execute('SELECT 1 FROM attempts WHERE ended IS NULL').fetchone()
    rows=db.execute('SELECT key,state,attempts,output_hash,spec FROM jobs').fetchall()
    for key,status,attempts,output,spec in rows:
     canonical=json.dumps(json.loads(spec),sort_keys=True,separators=(',',':')).encode()
     assert sha256(canonical).hexdigest()==key
     if status=='verified':assert digest(p.parent/'results'/(key+'.json'))==output and read(p.parent/'results'/(key+'.json'))['verified'] is True
    summaries[p.parent.name]={'states':dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state')),'attempts':db.execute('SELECT count(*) FROM attempts').fetchone()[0],'settings':state}
   else:assert not db.execute('SELECT 1 FROM cycles WHERE finished IS NULL').fetchone()
assert live_hashes()==initial
inventory={}
for root in [old,new]:
 actual={}
 for relative in ['model-status.json','pause-release.json']:
  p=root/relative
  if p.exists():assert not p.is_symlink();actual[relative]=digest(p)
 for directory in ['inputs','results','admissions','checkpoints','logs','health','batches','cycles','discovery','methods-watch','digests','submissions']:
  folder=root/directory
  assert not folder.is_symlink()
  for p in folder.rglob('*') if folder.exists() else []:
   assert not p.is_symlink()
   if p.is_file() and not(directory=='admissions' and p.name=='.lock'):actual[p.relative_to(root).as_posix()]=digest(p)
 assert actual==prep['evidence_sha256'];inventory[root.name]=len(actual)
 model=read(root/'model-status.json');assert model['model_calls']==0 and model['state'].startswith('paused')
schedules={}
for label in ['uk.lukeroyle.pdac.standing.v1','uk.lukeroyle.pdac.phase2']:
 p=Path.home()/'Library/LaunchAgents'/(label+'.plist');assert not p.exists() and not p.is_symlink()
 result=subprocess.run(['launchctl','print',f'gui/{os.getuid()}/{label}'],capture_output=True,text=True,timeout=10)
 assert result.returncode!=0 and re.search(r'Could not find service "?'+re.escape(label)+r'(?:"|\s|$)',result.stderr+result.stdout,re.I)
 schedules[label]='explicitly_absent'
assert live_hashes()==initial
receipt={'schema_version':1,'observed_utc':datetime.now(timezone.utc).isoformat(),'reviewer':'independent worker-audit agent; no production operations','verdict':'PASS','scope':'Prepared paused successor custody before first commissioning attempt; no execution or activation claim','approved_revision':prep['new_revision'],'preparation_sha256':digest(new/'preparation.json'),'config_sha256':{r.name:digest(r/'config.json') for r in [old,new,original]},'source_files_verified':{r.name:len(configs[r.name]['snapshot_sha256']) for r in [old,new,original]},'new_snapshot_matches_approved_source':True,'copied_ledger_logical_sha256':databases,'ledger_summaries':summaries,'evidence_files_identical_to_preparation':inventory,'schedules':schedules,'production_db_wal_hashes_stable_during_review':True,'commissioning_marker_absent':True,'model_lane_paused_zero_calls':True,'new_scientific_jobs':0,'reviewer_production_mutations':0,'approval_sha256':digest(B/'owner-approval.json'),'limitations':['Fresh health/A398769 execution gates remain enforced by the root operator and frozen commissioning path. This custody review does not perform or authorize a second attempt.']}
(B/'preparation-independent-review.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
print(json.dumps({k:receipt[k] for k in ['observed_utc','verdict','source_files_verified','ledger_summaries','evidence_files_identical_to_preparation','schedules','preparation_sha256']},indent=2))
