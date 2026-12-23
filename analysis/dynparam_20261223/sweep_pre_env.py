"""sweep_pre の確かめ: DOMCOL の組の上限なし・DENSE_DENSITY を常に疎の形を、上限に当たった問題で既定と比べる (1T・30 秒・種 1、4 本並列)。リポジトリの根から python3 analysis/dynparam_20261223/sweep_pre_env.py"""
import sys,json,os,subprocess,re
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'analysis/dynparam_20261223')
import ast,glob,gzip
def hit(key):
    o=[]
    for f in glob.glob('analysis/dynparam_20261223/logs/swpre2_*.gz'):
        for l in gzip.open(f,'rt',errors='replace'):
            if l.startswith('DYNPRE'):
                v=ast.literal_eval(l[7:]).get(key)
                if v and v[1]>0: o.append(re.search(r'swpre2_(.*)_s1',f)[1])
    return sorted(set(o))
dom=sorted(set(hit('m:DOMCOL_PAIRS')+hit('m:DOMCOL_PRED')+hit('m:DOMCOL_REV'))); den=hit('m:DENSE_DENSITY')
print('DOMCOL',dom); print('DENSE',den)
B={'ENOMOTO_MIP_DOMCOL_DIAG':'1','ENOMOTO_MIP_LOG':'1','ENOMOTO_T_MIP_SEED':'1','ENOMOTO_MIP_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
I={k:'1000000000000' for k in ('ENOMOTO_T_MIP_DOMCOL_MAX_PAIRS','ENOMOTO_T_MIP_DOMCOL_PRED_MAX_PAIRS','ENOMOTO_T_MIP_DOMCOL_REV_MAX_PAIRS')}
def run(a):
    p,tag,e,tl=a
    env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}; env.update(B); env.update(e)
    r=subprocess.run([sys.executable,'scripts/run_miplib_benchmark.py','--worker-ours',f'.miplib_cache/{p}.mps','--time-limit',str(tl),'--threads','1'],env=env,capture_output=True,text=True)
    j=json.loads([l for l in r.stdout.splitlines() if l.startswith('{')][-1])
    return p,tag,j['status'],j.get('nodes'),round(j['time'],1),[l[13:] for l in r.stderr.splitlines() if l.startswith('DOMCOL_DIAG')][:3]
J=[(p,t,e,30) for p in dom for t,e in (('def',{}),('nocap',I))]+[(p,t,e,30) for p in den for t,e in (('def',{}),('sparse',{'ENOMOTO_T_DENSE_DENSITY_THRESHOLD':'2'}))]
with ThreadPoolExecutor(4) as ex:
    for r in ex.map(run,J): print(*r,flush=True)
