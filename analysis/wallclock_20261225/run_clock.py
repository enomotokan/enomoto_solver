"""時計だけを変えて 1T の道筋が変わるかを見る: python3 run_clock.py <作業木> <clkshim.so> <出力の置き場> [--scales 1,0.001,10] [--probs P58|a,b] [--wall 90] [--jobs 4] [--tl 300]
同じ問題 (種 1、既定、1T) を、壁時計と CPU 時計の進みを scale 倍にして解き (clkshim.c)、ログから秒を除いて比べる。1 と違えば、時計が道筋を決めている所がある。
本当の秒で --wall を過ぎたら止め、共通の部分だけ比べる。scale が大きいと期限そのもの (--tl) が先に来るので、最後の切れ目の違いは数えない。
出力: <置き場>/<問題>_<scale>.log.gz と cmp.jsonl ({p, scale, tag, 最初に違う行})。"""
import argparse,gzip,json,os,re,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D=Path(__file__).resolve().parent; MAIN=D.parents[1]
a=argparse.ArgumentParser(); a.add_argument('wt'); a.add_argument('shim'); a.add_argument('out'); a.add_argument('--scales',default='1,0.001,10'); a.add_argument('--probs',default='P58'); a.add_argument('--wall',type=float,default=90); a.add_argument('--jobs',type=int,default=4); a.add_argument('--tl',type=float,default=300); a.add_argument('--sites'); a.add_argument('--not',dest='inv',action='store_true'); a.add_argument('--rec',action='store_true')
A=a.parse_args() if __name__=='__main__' else None
KEY=re.compile(r'(new incumbent|MIP-INC|cut round \d+: \d+ cuts|presolve: rows|root LP size|LP rows|^MIP: nodes|^MIP: node |restart|MIP: LCGBANK:|TICKS)')
NUM=re.compile(r'(?<![\w.])-?\d+(?:\.\d+)?(?:e[-+]?\d+)?\s?(?:s\b|ms\b|/s\b|secs?\b)|\(\d+\.\d+s?\)|(?<=\bin )\d+\.\d+\b|(?<=\bt )\d+\.\d+|(?<=MIP-INC )\S+')
def norm(l): return NUM.sub('#',l)
def key(ls): return [norm(l) for l in ls if re.search(r'new incumbent|MIP-INC|cut round \d+: \d+ cuts|root LP size|presolve: rows',l)]
def read(f): return gzip.open(f,'rt',errors='replace').read().split('\n')
def cmp(x,y):
    """(鍵の行の最初の違い, 秒を除いた全部の行の最初の違い)"""
    r=[]
    for f in (key,lambda ls:[norm(l) for l in ls if l.strip()]):
        u,v=f(x),f(y); i=next((i for i,(p,q) in enumerate(zip(u,v)) if p!=q),None)
        r.append(None if i is None else dict(i=i,n=[len(u),len(v)],a=u[i][:400],b=v[i][:400]))
    return r
def run(p,sc,out,wt,shim,wall,tl,rb,extra={},th='1'):
    g=out/f'{p}_{sc}{extra.get("_tag","")}.log.gz'
    if g.exists(): return g
    env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
    env.update(PYTHONPATH=str(wt/'python'),OPENBLAS_NUM_THREADS='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_TRACE_INC='1',LD_PRELOAD=str(shim),CLKF_SCALE=str(sc)); env.update({k:v for k,v in extra.items() if k[0]!='_'})
    t=out/(g.name[:-3]+'.tmp')
    with open(t,'w') as f:
        q=subprocess.Popen([sys.executable,str(wt/'scripts/run_miplib_benchmark.py'),'--worker-ours',str(rb.fetch(p,MAIN/'.miplib_cache')),'--time-limit',str(tl),'--threads',str(th)],cwd='/',env=env,stdout=f,stderr=f)
        t0=time.time(); n=extra.get('_lines') # _lines: ログがこの行数を超えたら止める (二分で、差の出る所まで見れば足りる)
        while q.poll() is None:
            try: q.wait(1); break
            except subprocess.TimeoutExpired: pass
            if time.time()-t0>wall or (n and open(t,errors='replace').read().count('\n')>n):
                q.terminate()
                try: q.wait(10)
                except subprocess.TimeoutExpired: q.kill(); q.wait()
                f.write('\nKILLED\n')
    with gzip.open(g,'wt') as z: z.write(t.read_text(errors='replace'))
    t.unlink(); return g
if __name__=='__main__':
    wt=Path(A.wt).resolve(); out=Path(A.out).resolve(); out.mkdir(parents=True,exist_ok=True); shim=Path(A.shim).resolve()
    sys.path[:0]=[str(wt/'scripts'),str(MAIN/'analysis/cbcimpl_20261029')]
    import run_miplib_benchmark as rb,probs
    P=list(probs.PROBS) if A.probs=='P58' else A.probs.split(','); S=A.scales.split(',')
    for p in P: rb.fetch(p,MAIN/'.miplib_cache')
    with ThreadPoolExecutor(A.jobs) as ex:
        R=dict(zip([(p,s) for p in P for s in S],ex.map(lambda j:run(*j,out,wt,shim,A.wall,A.tl,rb),[(p,s) for p in P for s in S])))
    n={}
    with open(out/'cmp.jsonl','w') as f:
        for p in P:
            x=read(R[p,S[0]])
            for s in S[1:]:
                k,al=cmp(x,read(R[p,s])); tag='same' if k is None else 'DIFF'; n[s,tag]=n.get((s,tag),0)+1
                f.write(json.dumps(dict(p=p,scale=s,tag=tag,key=k,all=al),ensure_ascii=False)+'\n')
    print(n)
