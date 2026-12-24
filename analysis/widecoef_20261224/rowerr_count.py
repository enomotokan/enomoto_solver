"""前処理だけ (時間 1 秒) で ROWERR の数え: cnt.py 一覧(名前の改行区切り) 出力"""
import sys,os,re,subprocess,json
from concurrent.futures import ThreadPoolExecutor
R='/home/user/enomoto_solver'; C=os.environ.get('CD',R+'/.miplib_cache')+'/'
ns=open(sys.argv[1]).read().split(); fs={x.split('.mps')[0]:C+x for x in os.listdir(C) if '.mps' in x}
def f(n):
    e=dict(os.environ,ENOMOTO_MIP_THREADS='1')
    t='1' if len(sys.argv)<4 else sys.argv[3]
    try: r=subprocess.run([sys.executable,R+'/scripts/run_miplib_benchmark.py','--worker-ours',fs[n],'--time-limit',t,'--threads','1'],env=e,capture_output=True,text=True,timeout=300,cwd='/')
    except subprocess.TimeoutExpired: return n,None
    m=re.findall(r'ROWERR end: tagged (\d+) relaxed (\d+) blocked (\d+) skipped (\d+) coef (\d+) domain (\d+)',r.stderr)
    return n,list(map(int,m[-1])) if m else None
with open(sys.argv[2],'a') as fo:
    for n,v in ThreadPoolExecutor(4).map(f,ns): fo.write(json.dumps([n,v])+'\n'); fo.flush()
