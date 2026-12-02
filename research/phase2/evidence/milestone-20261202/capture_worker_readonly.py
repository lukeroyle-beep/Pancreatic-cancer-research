"""Read-only installed-worker audit; writes only a disposable ledger copy and receipt."""
import argparse
import datetime as dt, hashlib, json, os, pathlib, re, sqlite3, subprocess, sys, tempfile, shutil
parser=argparse.ArgumentParser()
parser.add_argument('--runtime', type=pathlib.Path, required=True)
parser.add_argument('--output', type=pathlib.Path, required=True)
args=parser.parse_args()
R=args.runtime.resolve()
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def ro(p):
 d=sqlite3.connect(copied[p].as_uri()+'?mode=ro', uri=True); d.row_factory=sqlite3.Row; d.execute('PRAGMA query_only=ON'); d.execute('BEGIN'); return d
def jobs(r):
 with ro(r/'jobs.sqlite3') as d:
  rows=[dict(x) for x in d.execute('select key,stream,state,attempts,protocol,spec,output_hash,reason from jobs')]
  settings=dict(d.execute('select key,value from settings'))
  counts=dict(d.execute('select state,count(*) from jobs group by state'))
  attempts=d.execute('select count(*) from attempts').fetchone()[0]
 for x in rows:
  spec=json.loads(x.pop('spec')); x['action']=spec['action']
  p=r/'results'/(x['key']+'.json')
  x['output_checksum_matches']= bool(x['output_hash']) and p.is_file() and digest(p)==x['output_hash']
 return {'settings':settings,'counts':counts,'attempt_count':attempts,'jobs':rows}
db_paths=[R/'jobs.sqlite3', R/'programme.sqlite3', R.parent/'pdac/jobs.sqlite3']
db_files=[q for p in db_paths for q in [p,pathlib.Path(str(p)+'-wal')] if q.exists()]
before={str(p):digest(p) for p in db_files}
scratch=pathlib.Path(tempfile.mkdtemp(prefix='pdac-readonly-ledger-'))
copied={}
for p in db_paths:
 dest=scratch/p.parent.name/p.name; dest.parent.mkdir(exist_ok=True); shutil.copyfile(p,dest); copied[p]=dest
 wal=pathlib.Path(str(p)+'-wal')
 if wal.exists(): shutil.copyfile(wal,pathlib.Path(str(dest)+'-wal'))
assert before=={str(p):digest(p) for p in db_files}
config=json.loads((R/'config.json').read_text())
a={'observed_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'method':'Copied DB and WAL files with stable SHA256 before and after; SQLite mode=ro query_only transactions on disposable copies; local file SHA256; read-only launchctl and installed component probes','runtime':'pdac-standing-v2','source_revision':config['source_revision'],'config_sha256':digest(R/'config.json'),'live':jobs(R),'predecessor':jobs(R.parent/'pdac')}
a['snapshot_checks']={p:digest(R/'snapshot'/p)==sha for p,sha in config['snapshot_sha256'].items()}
a['environment']={'python':config['python'],'python_version':config['python_version'],'python_checksum_matches':digest(pathlib.Path(config['python']))==config['python_sha256'],'requirements_checksum_matches':digest(pathlib.Path.home()/'Research/phase1-validation-20261129/requirements.lock')==config['requirements_sha256'],'threads':config['threads']}
with ro(R/'programme.sqlite3') as d:
 a['programme_settings']=dict(d.execute('select key,value from settings'))
 a['source_counts']=dict(d.execute('select state,count(*) from sources group by state'))
 a['cycles']={'count':d.execute('select count(*) from cycles').fetchone()[0], 'last':dict(d.execute('select id,started,finished,trigger,receipt from cycles order by id desc limit 1').fetchone())}
 a['cycles']['last']['receipt']=json.loads(a['cycles']['last']['receipt'])
 a['fault_counts']=[dict(x) for x in d.execute('select component,reason,count(*) count from faults group by component,reason')]
for f in ['health/latest-pre.json','health/latest-post.json','health/latest-cycle.json','model-status.json']:
 a[f]={'sha256':digest(R/f),'value':json.loads((R/f).read_text())}
service=subprocess.run(['launchctl','print',f'gui/{os.getuid()}/uk.lukeroyle.pdac.standing.v1'],capture_output=True,text=True)
a['schedule']={'returncode':service.returncode}
for name,pattern in [('runs',r'\bruns = (\d+)'),('last_exit_code',r'last exit code = (\d+)'),('interval_seconds',r'run interval = (\d+)'),('active_count',r'\bactive count = (\d+)')]:
 m=re.search(pattern,service.stdout);a['schedule'][name]=int(m[1]) if m else None
a['schedule']['expected_control']=str(R/'control') in service.stdout
a['schedule']['expected_action']='scheduled-cycle' in service.stdout
sys.path.insert(0,str(R/'snapshot'));from pdac import health
stages=[]; original=health.command
def traced(argv):
 label={'curl':'home_assistant_http','VBoxManage':'home_assistant_vm','ps':'process_table','memory_pressure':'memory_available','sysctl':'memory_pressure'}.get(pathlib.Path(argv[0]).name,'unknown')
 try:
  value=original(argv);stages.append({'component':label,'passed':True});return value
 except Exception as e:
  stages.append({'component':label,'passed':False,'exception_type':type(e).__name__});raise
health.command=traced
a['fresh_probe']=health.probe(R)
a['fresh_probe_components']=stages
a['mathematics_dispatcher_lock_exists']=(pathlib.Path.home()/'Research/runs/a398769/dispatcher.lock').is_file()
a['schedule_stderr']={'size_bytes':(R/'logs/schedule-errors.log').stat().st_size,'sha256':digest(R/'logs/schedule-errors.log')}
a['limits']={'single_pdac_job':True,'combined_cores':2,'min_free_bytes':health.MIN_FREE,'max_runtime_bytes':health.MAX_DISK,'sampled_max_rss_bytes':health.MAX_RSS,'max_job_seconds':300}
assert before=={str(p):digest(p) for p in db_files}
a['database_hashes_stable']=True
a['database_sha256']={p.name+'_'+p.parent.name:before[str(p)] for p in db_files}
args.output.write_text(json.dumps(a,indent=2,sort_keys=True)+'\n')
print(json.dumps({'observed_utc':a['observed_utc'],'settings':a['live']['settings'],'job_counts':a['live']['counts'],'attempts':a['live']['attempt_count'],'snapshot_files_verified':sum(a['snapshot_checks'].values()),'latest_cycle':a['cycles']['last']['id'],'last_postflight':a['health/latest-post.json']['value'],'fresh_probe':a['fresh_probe'],'probe_components':stages,'schedule':a['schedule'],'predecessor_jobs':a['predecessor']['jobs']},indent=2))
