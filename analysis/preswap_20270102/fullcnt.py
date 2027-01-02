"""緩めた行がある・根の値が違う問題を最後まで (60 秒) 解き、後処理で破れて前処理なしに落ちた回数を数える"""
import json,os,subprocess,collections
from concurrent.futures import ThreadPoolExecutor
D=collections.defaultdict(dict)
for l in open('/home/user/psw/n/rc.jsonl'): r=json.loads(l); D[r['p']][r['arm']]=r
P=[p for p,d in D.items() if any(r['nrel'] for r in d.values()) or len({(r['lp'],r['size']) for r in d.values()})>1]
V='/home/user/psw/'; A=dict(new=(V+'fix9/python',{}),before=(V+'fix9/python',dict(ENOMOTO_T_SPARSIFY_TERM_RANGE='0',ENOMOTO_T_ROWERR_SPARSIFY_NEW='0')),bad=(V+'fix7/python',{}))
def one(t):
    p,a=t; e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}|dict(OPENBLAS_NUM_THREADS='1',PYTHONPATH=A[a][0],ENOMOTO_MIP_LOG='1')|A[a][1]
    o=subprocess.run(['python3','analysis/rel240g_20261228/worker.py','ours',f'.miplib_cache/{p}.mps','60','1','1e-4'],env=e,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace').stdout
    j=[json.loads(l) for l in o.splitlines() if l.startswith('{"status"')]
    r=dict(p=p,arm=a,nopre=o.count('solving without presolve')+o.count('again without presolve'),**(j[-1] if j else {})); open('/home/user/psw/n/full.jsonl','a').write(json.dumps(r)+'\n')
with ThreadPoolExecutor(3) as ex: list(ex.map(one,[(p,a) for p in P for a in A]))
