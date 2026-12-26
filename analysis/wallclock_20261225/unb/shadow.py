# 9.2 節の「残りの手間の予算の中で終わらない縮み方」の条件の影の数え (creep_shadow.patch を当てた版、道筋は変えない):
# python3 shadow.py <作業木> <出力.jsonl> <ログの置き場> <スレッド数> <同時の数> <制限秒> <問題の一覧 (1 行 1 名)>
import sys,os,re,json,subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
wt,outf,logd,th,jobs,tl,lst=sys.argv[1:8]; M=Path(__file__).resolve().parents[3]; logd=Path(logd); logd.mkdir(exist_ok=True,parents=True)
sys.path.insert(0,str(M/'scripts')); import run_miplib_benchmark as rb
done={(r['p'],r['th']) for r in map(json.loads,open(outf))} if os.path.exists(outf) else set()
P=[l.strip() for l in open(lst) if l.strip() and (l.strip(),th) not in done]
def one(p):
    tmp=logd/'mps'; own=not (M/'.miplib_cache'/(p+'.mps')).exists(); mps=rb.fetch(p,tmp if own else M/'.miplib_cache')
    env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}; env.update(PYTHONPATH=wt+'/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_CREEPSHADOW='1')
    g=logd/f'{p}_{th}.log'
    with open(g,'w') as f: subprocess.run([sys.executable,wt+'/scripts/run_miplib_benchmark.py','--worker-ours',str(mps),'--time-limit',tl,'--threads',th],cwd='/',env=env,stdout=f,stderr=f)
    if own: mps.unlink()
    L=open(g,errors='replace').read().split('\n'); j=next((json.loads(l) for l in L if l.startswith('{"status')),{}); C=[l for l in L if l.startswith('CREEPSH')]
    r=dict(p=p,th=th,st=j.get('status'),t=j.get('time'),n=j.get('nodes'),lines=len(C),kinds={k:sum(l.startswith('CREEPSH '+k) for l in C) for k in ('search first','search fires','probing','clause_simp')},sample=C[:200])
    print(p,th,r['st'],r['kinds'],flush=True); return r
with ThreadPoolExecutor(int(jobs)) as ex, open(outf,'a') as f:
    for r in ex.map(one,P): f.write(json.dumps(r)+'\n'); f.flush()
