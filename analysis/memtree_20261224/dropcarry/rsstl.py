"""RSS の時刻つきの記録: python3 rsstl.py 版 問題 種 上限 KEY=VAL.. 0.25 秒ごとの RSS と、再スタートの行の時刻を出す"""
import sys,os,subprocess,threading,time,json
ver,p,s,tl=sys.argv[1:5]; f=next(x for x in (f'/home/user/enomoto_solver/.miplib_cache/{p}.mps',f'/home/user/miplib_dl/{p}.mps') if os.path.exists(x))
env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}; env.update(OPENBLAS_NUM_THREADS='1',PYTHONHASHSEED='0',PYTHONPATH=f'/home/user/es_ab/{ver}/python',ENOMOTO_T_MIP_SEED=s,ENOMOTO_MIP_LOG='1')
for q in sys.argv[5:]: a,b=q.split('=',1); env[a]=b
t0=time.time(); P=subprocess.Popen([sys.executable,'/home/user/enomoto_solver/scripts/run_miplib_benchmark.py','--worker-ours',f,'--time-limit',tl,'--threads','1'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,cwd='/')
ev=[]
def rd():
    for l in P.stderr:
        if any(k in l for k in ('MIP: restart ','RESTART_DROP_FIXED','solving the root LP','MIP: root LP ','SHRINK')): ev.append((time.time()-t0,l.strip()[:130]))
h=threading.Thread(target=rd); h.start(); R=[]
def kids(pid):
    o=[pid]
    for t in os.listdir(f'/proc/{pid}/task'):
        for c in open(f'/proc/{pid}/task/{t}/children').read().split(): o+=kids(int(c))
    return o
while P.poll() is None:
    try:
        m=sum(int(open(f'/proc/{q}/statm').read().split()[1])*4//1024 for q in kids(P.pid)); R.append((time.time()-t0,m))
    except (FileNotFoundError,ProcessLookupError): pass
    time.sleep(0.25)
h.join(); pk=max(R,key=lambda x:x[1]); print('最大',pk,'終わり',R[-1])
for i,(t,l) in enumerate(ev):
    n=ev[i+1][0] if i+1<len(ev) else 1e9; w=[m for x,m in R if t<=x<n]; print(f"{t:7.1f} RSS {next((m for x,m in R if x>=t),0):5d} 次までの最大 {max(w,default=0):5d} | {l}")
