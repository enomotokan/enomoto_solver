# LCGPROPBUD (9.2.2 節) の切・入: 働いた回数 (= 道筋が変わる問題) と秒を取る:
# python3 prop_bud.py <作業木> <出力.jsonl> <ログの置き場> <スレッド数> <同時の数> <制限秒> <種> <腕 (1 か 0,1)> <問題の一覧 (1 行 1 名)>
# 済んだ (問題, 腕, 種, 制限秒) は飛ばす。同じ問題の腕は続けて直列に回す (偶数番目は切から、奇数番目は入から)
import sys,os,re,json,subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
wt,outf,logd,th,jobs,tl,seed,arms,lst=sys.argv[1:10]; M=Path(__file__).resolve().parents[3]; logd=Path(logd); logd.mkdir(exist_ok=True,parents=True)
sys.path.insert(0,str(M/'scripts')); import run_miplib_benchmark as rb
key=lambda r:(r['p'],r['a'],r['s'],r['tl'],r['th'])
done={key(r) for r in map(json.loads,open(outf))} if os.path.exists(outf) else set()
P=[l.strip() for l in open(lst) if l.strip()]
def one(ip):
    i,p=ip; A=arms.split(','); A=A[::-1] if i%2 else A; A=[a for a in A if (p,a,seed,tl,th) not in done]
    if not A: return []
    c=M/'.miplib_cache'/(p+'.mps'); own=not c.exists(); mps=rb.fetch(p,logd/'mps' if own else c.parent); R=[]
    for a in A:
        env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}; env.update(PYTHONPATH=wt+'/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_T_MIP_SEED=seed,ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_LCGPROPBUD=a)
        g=logd/f'{p}_{th}_{seed}_{a}_{tl}.log'
        with open(g,'w') as f: subprocess.run([sys.executable,wt+'/scripts/run_miplib_benchmark.py','--worker-ours',str(mps),'--time-limit',tl,'--threads',th],cwd='/',env=env,stdout=f,stderr=f)
        j={}; n=0; o=0.0
        for l in open(g,errors='replace'):
            if l.startswith('{"status'): j=json.loads(l)
            m=re.search(r'LCGPROPBUD: .*used (\S+), budget (\S+)\)',l)
            if m: n+=1; o=max(o,float(m[1])/float(m[2]))
        g.unlink()
        R.append(dict(p=p,a=a,s=seed,tl=tl,th=th,st=j.get('status'),t=j.get('time'),n=j.get('nodes'),obj=j.get('objective'),fire=n,over=round(o,3)))
    if own: mps.unlink()
    print(R,flush=True); return R
with ThreadPoolExecutor(int(jobs)) as ex, open(outf,'a') as f:
    for rs in ex.map(one,enumerate(P)):
        for r in rs: f.write(json.dumps(r)+'\n')
        f.flush()
