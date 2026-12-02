from pathlib import Path
from hashlib import sha256
from datetime import datetime,timezone
from contextlib import closing
import json,sqlite3,tempfile,shutil,subprocess,os,re,sys
B=Path('/private/tmp/pdac-live-release-20261202');S=Path('/private/tmp/pdac-evidence-milestone-20261202')
R=Path('/Users/lukesmacminim41/Documents/ChatGPT/Pancreatic Cancer Research/runtime');new=R/'pdac-standing-v3';old=R/'pdac-standing-v2';original=R/'pdac'
def read(p):return json.loads(p.read_text())
def digest(p):return sha256(p.read_bytes()).hexdigest()
def key(x):return sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def logical(db):return sha256(('\n'.join(db.iterdump())+'\n').encode()).hexdigest()
prep=read(new/'preparation.json');comm=read(new/'commissioning.json');cycle=comm['cycle'];selected=comm['selected_job'];spec=selected['spec'];jobkey=selected['key']
assert comm['status']=='failed_paused' and cycle['status']=='partial' and cycle['trigger']=='commissioning' and cycle['cycle_id']==152
assert cycle['source_revision']==comm['source_revision']==prep['new_revision']=='571c8975be95801bdab2b27b7d1e8f82a7ce2bea'
assert comm['preparation_sha256']==digest(new/'preparation.json') and comm['disposition_sha256']==key(comm['disposition'])
assert key(spec)==selected['spec_sha256']==jobkey==cycle['worker']['key']
assert len(comm['stop_attempts'])==1 and comm['stop_attempts'][0]['quiescent'] and comm['stop_attempts'][0]['schedule_absent']
assert read(B/'commission-stop.json')=={'quiescent':True,'schedule_absent':True,'status':'commissioning_stopped_paused'}
manifest=read(new/'admissions'/(spec['scientific_key']+'.json'));entry,=manifest['inputs']
assert key(manifest)==spec['manifest_sha256'] and spec['protocol']=='source-qualification-v1:'+manifest['protocol_sha256']
assert spec['action']=='source_qualification_v1' and entry['source_id']=='MED:42632864' and manifest['stream']=='PCR-001'
payload=(new/'inputs'/(entry['sha256']+'.blob')).read_bytes();assert sha256(payload).hexdigest()==entry['sha256']==spec['input_sha256'] and len(payload)==entry['size_bytes']
result=read(new/'results'/(jobkey+'.json'));assert result['verified'] and result['source_payload_sha256']==entry['sha256']
# Pure, read-only interpretation checks: no execute_qualification, admission,
# dispatch, control invocation, live source request or persistent database.
sys.path.insert(0,str(new/'snapshot'));from pdac import qualification
primary=qualification.metadata(payload,entry['format'],entry['source_id'])
independent=qualification.metadata(payload,entry['format'],entry['source_id'],independent=True)
assert primary==independent==result['source_metadata']
assert key(qualification.substantive_metadata(primary))==entry['metadata_sha256']
assert result['verification']['external_outcome_access']=='none'
assert all(result['evidence_decision'][k]=='unresolved' for k in ['linked_file_access','linked_file_rights','scientific_suitability'])
configs={}
for root in [old,new,original]:
 cfg=read(root/'config.json');configs[root.name]=cfg
 assert all(digest(root/'snapshot'/p)==h for p,h in cfg['snapshot_sha256'].items())
assert digest(old/'config.json')==prep['old_config_sha256'] and digest(new/'config.json')==prep['new_config_sha256'] and digest(original/'config.json')==prep['predecessor_config_sha256']
paths=[r/n for r in [old,new] for n in ['jobs.sqlite3','programme.sqlite3']]+[original/'jobs.sqlite3']
candidates=[q for p in paths for q in [p,Path(str(p)+'-wal')]]
def hashes():return {str(p):digest(p) for p in candidates if p.exists()}
before=hashes();states={};attempts={};provider=[];faults=[];counts={};latest={}
with tempfile.TemporaryDirectory(prefix='pdac-terminal-review-') as temporary:
 for p in paths:
  target=Path(temporary)/p.parent.name/p.name;target.parent.mkdir(exist_ok=True);shutil.copyfile(p,target)
  wal=Path(str(p)+'-wal')
  if wal.exists():shutil.copyfile(wal,Path(str(target)+'-wal'))
  assert hashes()==before
  with closing(sqlite3.connect(target.as_uri()+'?mode=ro',uri=True)) as db:
   db.execute('PRAGMA query_only=ON');assert db.execute('PRAGMA quick_check').fetchone()==('ok',)
   if p.parent==old:assert logical(db)==prep['databases'][p.name]['logical_sha256']
   elif p.parent==original:assert logical(db)==prep['original_custody']['jobs_logical_sha256']
   if p.name=='jobs.sqlite3':
    state=dict(db.execute('SELECT key,value FROM settings'));states[p.parent.name]=state
    expected=prep['old_pause_settings'] if p.parent==old else prep['predecessor_pause_settings'] if p.parent==original else None
    if expected is not None:assert state==expected
    else:assert state['paused']=='1' and state['pause_reason']=='commissioning_failed'
    assert not db.execute('SELECT 1 FROM attempts WHERE ended IS NULL').fetchone()
    assert not db.execute("SELECT 1 FROM jobs WHERE state='running'").fetchone()
    counts[p.parent.name]=dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state'))
    attempts[p.parent.name]=db.execute('SELECT count(*) FROM attempts').fetchone()[0]
    for k,status,number,output in db.execute('SELECT key,state,attempts,output_hash FROM jobs'):
     if status=='verified':assert digest(p.parent/'results'/(k+'.json'))==output
    if p.parent==new:
     row=db.execute('SELECT spec,state,attempts,output_hash FROM jobs WHERE key=?',(jobkey,)).fetchone()
     assert json.loads(row[0])==spec and row[1:3]==('verified',1) and row[3]==digest(new/'results'/(jobkey+'.json'))
     attempt=db.execute('SELECT job_key,started,ended,outcome,elapsed FROM attempts ORDER BY id DESC LIMIT 1').fetchone()
     assert attempt[0]==jobkey and attempt[2] is not None and attempt[3]=='verified'
     assert datetime.fromisoformat(manifest['locked_at']).timestamp()<=datetime.fromisoformat(selected['selected_utc']).timestamp()<=attempt[1]
     latest={'job_key':attempt[0],'started':attempt[1],'ended':attempt[2],'outcome':attempt[3],'elapsed':attempt[4]}
   elif p.parent==new:
    assert not db.execute('SELECT 1 FROM cycles WHERE finished IS NULL').fetchone()
    dbcycle=db.execute('SELECT trigger,receipt FROM cycles WHERE id=152').fetchone();assert dbcycle[0]=='commissioning' and json.loads(dbcycle[1])==cycle
    assert db.execute('SELECT count(*) FROM cycles').fetchone()[0]==152
    assert db.execute('SELECT count(*) FROM cycles WHERE id>151 AND trigger!=?',('commissioning',)).fetchone()[0]==0
    provider=db.execute("SELECT url,sha256,bytes,status,semantic_hash,source_id,stream FROM retrievals WHERE status='ok' AND stream=? AND source_id=? AND sha256=? AND bytes=?",(manifest['stream'],entry['source_id'],entry['sha256'],entry['size_bytes'])).fetchall()
    assert provider and any(row[0]==entry['provider_retrieval']['url'] and row[4]==entry['metadata_sha256'] for row in provider)
    faults=db.execute('SELECT component,reason FROM faults WHERE observed>=? AND observed<=?',(cycle['started'],cycle['finished'])).fetchall()
assert hashes()==before
assert counts['pdac-standing-v3']=={'queued':1,'verified':103} and attempts['pdac-standing-v3']==103
assert attempts['pdac-standing-v2']==102 and attempts['pdac']==1
for relative,h in prep['evidence_sha256'].items():assert digest(old/relative)==h
assert not(new/'cutover.json').exists()
schedules={}
for label in ['uk.lukeroyle.pdac.standing.v1','uk.lukeroyle.pdac.phase2']:
 p=Path.home()/'Library/LaunchAgents'/(label+'.plist');assert not p.exists() and not p.is_symlink()
 q=subprocess.run(['launchctl','print',f'gui/{os.getuid()}/{label}'],capture_output=True,text=True,timeout=10)
 assert q.returncode!=0 and re.search(r'Could not find service "?'+re.escape(label)+r'(?:"|\s|$)',q.stderr+q.stdout,re.I)
 schedules[label]='explicitly_absent'
post=read(new/'health/latest-post.json');assert post['healthy'] and post['ha_ok'] and post['vm_running'] and post['collector_ok'] and not post['reasons']
assert cycle['worker']['post_health'] is True
for root in [old,new]:
 model=read(root/'model-status.json');assert model['state'].startswith('paused') and model['model_calls']==0
assert comm['model_calls']==comm['additional_spend_gbp']==0
search_errors=[x for x in cycle['discovery']['searches'] if x.get('reason')=='TimeoutError'];source_errors=[x for x in cycle['discovery']['sources'] if x.get('reason')=='TimeoutError']
assert len(search_errors)==4 and len(source_errors)==3
watch=cycle['discovery']['methods_watch'];assert watch['reason']=='provider_browser_challenge' and watch['status_code']==200
assert hashes()==before
receipt={'schema_version':1,'observed_utc':datetime.now(timezone.utc).isoformat(),'reviewer':'independent worker-audit agent','verdict':'NONACCEPTED_PILOT_SAFELY_STOPPED','cycle_id':152,'cycle_status':'partial','commissioning_status':'failed_paused','activation_eligible':False,'natural_cycle_performed':False,'retry_authorized':False,'new_runtime_states':counts['pdac-standing-v3'],'attempt_counts':attempts,'pause_settings':states,'new_metadata_result':{'job_key':jobkey,'source_id':entry['source_id'],'stream':'PCR-001','input_sha256':entry['sha256'],'input_bytes':len(payload),'output_sha256':digest(new/'results'/(jobkey+'.json')),'selected_spec_sha256':key(spec),'manifest_sha256':key(manifest),'protocol_sha256':manifest['protocol_sha256'],'prospective_lock_precedes_selection_and_attempt':True,'provider_receipt_matches':True,'primary_python_and_independent_sqlite_readers_match':True,'verification_method':'Read-only calls of the two frozen metadata readers on retained bytes; no job wrapper/dispatch or network; compare exact source_metadata and semantic hash','attempt':latest,'scientific_suitability':'unresolved','file_rights':'unresolved','biological_result':False},'failure_evidence':{'search_timeout_count':4,'source_timeout_count':3,'methods_watch_reason':watch['reason'],'methods_watch_status_code':200,'source_faults':faults,'cause_scope':'Frozen paths recorded TimeoutError and detector challenge; no network or remote-service root cause established. Methods-watch receipt retains digest, not raw body; detector classification cannot be independently reparsed here.'},'postflight_healthy':True,'postflight_sha256':digest(new/'health/latest-post.json'),'v2_original_custody_preserved':True,'old_evidence_files_verified':len(prep['evidence_sha256']),'old_source_files_verified':34,'new_source_files_verified':39,'original_source_files_verified':19,'schedules':schedules,'single_stop_quiescent':True,'cutover_receipt_absent':True,'model_lane_paused_zero_calls':True,'production_db_wal_hashes_stable_during_review':True,'reviewer_live_source_requests':0,'reviewer_production_mutations':0,'files_sha256':{str(p):digest(p) for p in [new/'preparation.json',new/'commissioning.json',new/'results'/(jobkey+'.json'),new/'admissions'/(spec['scientific_key']+'.json'),new/'cycles/152.json',B/'commission-stop.json',B/'preparation-independent-review.json']}}
(B/'terminal-independent-review.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
print(json.dumps({k:receipt[k] for k in ['observed_utc','verdict','new_runtime_states','attempt_counts','pause_settings','postflight_healthy','schedules','single_stop_quiescent','activation_eligible','natural_cycle_performed']},indent=2))
