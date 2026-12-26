# 上限のない整数列を持つ MIPLIB の問題で LCGCREEP の切・入を交互に解く:
# python3 creep_real.py <作業木> <出力.jsonl> <ログの置き場> <スレッド数> <種,..> <制限秒> <問題,..>
# 秒・最大 RSS・守りが働いた回数 (場所ごと)・道筋 (暫定解・カットの周・根の LP の行、秒を除く) が切と同じかを出す
import sys,os,re,json,subprocess,resource,time,hashlib
from pathlib import Path
from collections import Counter
wt,outf,logd,th,seeds,tl,P=sys.argv[1:8]
M=Path(__file__).resolve().parents[3]; logd=Path(logd); logd.mkdir(exist_ok=True,parents=True)
NUM=re.compile(r'(?<![\w.])-?\d+(?:\.\d+)?(?:e[-+]?\d+)?\s?(?:s\b|ms\b|secs?\b)|\(\d+\.\d+s?\)|(?<=\bin )\d+\.\d+\b|(?<=\bt )\d+\.\d+|(?<=MIP-INC )\S+')
def one(p,a,s):
    env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
    env.update(PYTHONPATH=wt+'/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_T_MIP_SEED=s,ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_TRACE_INC='1',ENOMOTO_MIP_LCGCREEP=a)
    g=logd/f'{p}_{th}_{s}_{a}.log'
    with open(g,'w') as f:
        q=subprocess.Popen([sys.executable,wt+'/scripts/run_miplib_benchmark.py','--worker-ours',str(M/'.miplib_cache'/(p+'.mps')),'--time-limit',tl,'--threads',th],cwd='/',env=env,stdout=f,stderr=f)
        _,_,ru=os.wait4(q.pid,0); q.returncode=0
    L=open(g,errors='replace').read().split('\n'); j=next((json.loads(l) for l in L if l.startswith('{"status')),{})
    key=[NUM.sub('#',l) for l in L if re.search(r'new incumbent|MIP-INC|cut round \d+: \d+ cuts|root LP size|presolve: rows',l)]
    c=Counter(m[1] for l in L if (m:=re.search(r'LCGCREEP \(([^)]*)\)',l)))
    return dict(p=p,th=th,s=s,a=a,st=j.get('status'),t=j.get('time'),n=j.get('nodes'),obj=j.get('objective'),mb=ru.ru_maxrss//1024,fire=dict(c)),key
with open(outf,'a') as f:
    for i,p in enumerate(P.split(',')):
        for s in seeds.split(','):
            K={}
            for a in ('01','10')[(i+int(s))%2]:
                r,K[a]=one(p,a,s)
                if len(K)==2:
                    n=min(map(len,K.values())); r['same_path']=K['0'][:n]==K['1'][:n]; r['lines']=[len(K['0']),len(K['1'])]
                f.write(json.dumps(r)+'\n'); f.flush(); print(r,flush=True)
