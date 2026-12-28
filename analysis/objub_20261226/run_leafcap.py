# LCGLEAFCAP の入切: kumeu 1T (sX・札なし、900 秒)、小さい問題 (300 秒)。直列
import subprocess,os,json,re,sys
S='/tmp/claude-0/s/791432708103/scratchpad'; R='/home/user/enomoto_solver'
def go(tag,f,lim,cap,**x):
    e={a:b for a,b in os.environ.items() if not a.startswith('ENOMOTO_')}
    e.update(PYTHONPATH=S+'/pkgz',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS='1',ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_DIAG_LCGB='1',**x)
    if cap: e['ENOMOTO_MIP_LCGLEAFCAP']='1'
    L=f'{S}/w32/{tag}.{cap}.log'
    with open(L,'w') as o: p=subprocess.Popen(['python3',R+'/scripts/run_miplib_benchmark.py','--worker-ours',f,'--time-limit',str(lim),'--threads','1'],env=e,stdout=o,stderr=o); os.wait4(p.pid,0)
    t=open(L,errors='replace').read(); m=re.findall(r'^\{"status.*$',t,re.M)
    d=dict(tag=tag,cap=cap,fire=t.count('MIP: LCGLEAFCAP'),r=json.loads(m[-1]) if m else None)
    open(S+'/w32/res.jsonl','a').write(json.dumps(d)+'\n')
K=S+'/hn/neos-3656078-kumeu.mps'
go('kumeu_s',K,900,1,ENOMOTO_MIP_LPCUT='s',ENOMOTO_MIP_DEBUG_DUMP_LEAF_LP=S+'/w32/leaf')
pass
import glob
for i,n in enumerate(('noswot','timtab1','neos5')):
    f=sorted(glob.glob(f'{R}/.miplib_cache/{n}.mps*'))[0]
    for c in ((0,1) if i%2 else (1,0)): go(n,f,300,c)
