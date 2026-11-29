#!/usr/bin/env python3
"""Observe launchd only; never submit, dispatch, kickstart or change schedules."""
import argparse
import datetime as dt
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import time


def utc(): return dt.datetime.now(dt.timezone.utc).isoformat()

def launch(label):
    r=subprocess.run(['launchctl','print',f'gui/{__import__("os").getuid()}/{label}'],capture_output=True,text=True,timeout=10)
    values={}
    for k in ('state','runs','last exit code','run interval','pid'):
        m=re.search(r'(?m)^\s*'+re.escape(k)+r' = (.+)$',r.stdout)
        if m: values[k]=m.group(1)
    return {'exit_code':r.returncode,**values}


def rows(root):
    with sqlite3.connect((root/'programme.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
        cycles=[json.loads(r[0]) for r in db.execute('SELECT receipt FROM cycles WHERE receipt IS NOT NULL ORDER BY id')]
    with sqlite3.connect((root/'jobs.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
        jobs={r[0]:{'state':r[1],'attempts':r[2],'output_hash':r[3]} for r in db.execute('SELECT key,state,attempts,output_hash FROM jobs')}
    return cycles,jobs


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();root=a.root.resolve()
    before_time=utc();baseline=launch('uk.lukeroyle.pdac.standing.v1');before_cycles,before_jobs=rows(root)
    ids={r['cycle_id'] for r in before_cycles}
    assert baseline['exit_code']==0 and baseline.get('state')=='not running'
    start=time.monotonic();deadline=start+1250
    while time.monotonic()<deadline:
        time.sleep(10)
        current=launch('uk.lukeroyle.pdac.standing.v1');cycles,jobs=rows(root)
        fresh=[r for r in cycles if r['cycle_id'] not in ids and r.get('trigger')=='launchd']
        if int(current.get('runs','0'))>int(baseline.get('runs','0')) and current.get('state')=='not running' and fresh:
            report={'status':'observed','observation_started_utc':before_time,'observed_utc':utc(),
                    'elapsed_seconds':round(time.monotonic()-start,3),'baseline_registration':baseline,
                    'final_registration':current,'natural_cycles':fresh,'before_jobs':before_jobs,'after_jobs':jobs,
                    'predecessor_registration':launch('uk.lukeroyle.pdac.phase2'),
                    'method':'Read-only launchctl counters plus independently persisted cycle/job ledgers. No dispatch, submission or kickstart from this observer.'}
            a.output.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
            print(json.dumps({'status':'observed','cycles':[r['cycle_id'] for r in fresh],'elapsed_seconds':report['elapsed_seconds'],'last_exit_code':current.get('last exit code')}),flush=True)
            return
    report={'status':'not_observed_within_bound','started_utc':before_time,'ended_utc':utc(),'baseline':baseline,'last':launch('uk.lukeroyle.pdac.standing.v1')}
    a.output.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report),flush=True)


if __name__=='__main__': main()
