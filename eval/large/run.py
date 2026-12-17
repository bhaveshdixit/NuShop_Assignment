"""Run all cases in separate grader processes from the dedicated grader venv."""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
CASES=ROOT/'eval/large/cases.jsonl'
PYTHON=ROOT/'.grader-venv/bin/python'
UV=shutil.which('uv')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--limit',type=int)
    parser.add_argument('--workers',type=int,default=8)
    parser.add_argument('--ids',nargs='*')
    parser.add_argument('--case-file',default=str(CASES))
    parser.add_argument('--output')
    args=parser.parse_args()
    if not PYTHON.exists() or not UV: raise SystemExit('Create .grader-venv and install uv first; see README.')
    cases=[json.loads(x) for x in Path(args.case_file).read_text().splitlines()]
    if args.ids: cases=[c for c in cases if c['id'] in args.ids]
    if args.limit: cases=cases[:args.limit]
    results=[]
    live_lock=threading.Lock()
    def one(case,base):
        lock = live_lock if case['kind'] in ('live_product','out_of_scope') else threading.Lock()
        with lock, tempfile.TemporaryDirectory(prefix=case['id']+'-',dir=base) as isolated:
            if case['kind'] in ('live_product','out_of_scope'): time.sleep(3)
            env=os.environ.copy()
            env['PYTHONDONTWRITEBYTECODE']='1'
            try:
                venv=Path(isolated)/'venv'
                env['UV_CACHE_DIR']=os.environ.get('UV_CACHE_DIR',str(ROOT/'.grader-cache'))
                subprocess.run([UV,'venv','--python',str(PYTHON),str(venv)],check=True,capture_output=True,text=True,env=env,timeout=20)
                subprocess.run([UV,'pip','install','--offline','--python',str(venv/'bin/python'),'-r',str(ROOT/'requirements.txt')],check=True,capture_output=True,text=True,env=env,timeout=20)
                proc=subprocess.run([str(venv/'bin/python'),str(ROOT/'eval/large/grade_case.py')],input=json.dumps(case),text=True,capture_output=True,cwd=isolated,env=env,timeout=45)
                try: return json.loads(proc.stdout)
                except json.JSONDecodeError: return {'id':case['id'],'kind':case['kind'],'passed':False,'error':proc.stderr[-500:]}
            except subprocess.TimeoutExpired:
                return {'id':case['id'],'kind':case['kind'],'passed':False,'error':'grader timeout'}
            except subprocess.CalledProcessError as exc:
                return {'id':case['id'],'kind':case['kind'],'passed':False,'error':'grader environment setup failed: '+(exc.stderr or '')[-300:]}
    with tempfile.TemporaryDirectory(prefix='nushop-grade-') as base:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures={pool.submit(one,case,base):case for case in cases}
            for i,future in enumerate(as_completed(futures),1):
                results.append(future.result())
                if i%50==0: print(f'Graded {i}/{len(cases)}',flush=True)
    results.sort(key=lambda r:r['id'])
    counts=Counter((r.get('kind'),r['passed']) for r in results)
    for kind in ('product','live_product','help_retrieval','order_status','out_of_scope'):
        yes=counts[kind,True]; no=counts[kind,False]
        print(f'{kind}: {yes}/{yes+no} passed')
    failed=[r for r in results if not r['passed']]
    print('Total:',len(results)-len(failed),'/',len(results),'passed')
    output=Path(args.output) if args.output else ROOT/'eval/large/results.json'
    output.write_text(json.dumps({'summary':{'total':len(results),'passed':len(results)-len(failed),'failed':len(failed)},'results':results},indent=2)+'\n')
    print('Results:',output)
    print('First failures:',json.dumps(failed[:10],indent=2))
    raise SystemExit(1 if failed else 0)

if __name__=='__main__': main()
