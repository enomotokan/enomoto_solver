"""種 k を、スレッド数 t・MIP の種 1..N で並べて解き、値の分布を出す: seeds.py k t N 並列 [印=値 ...]"""
import sys,os,re,subprocess,collections
from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/791432708103/scratchpad'
k,t,N,par=sys.argv[1:5]; ex=dict(a.split('=',1) for a in sys.argv[5:])
def f(s):
    e=dict(os.environ,PYTHONPATH=S+'/relnew',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS=t,ENOMOTO_T_MIP_SEED=str(s),**ex)
    r=subprocess.run([sys.executable,S+'/one.py',k],env=e,capture_output=True,text=True,timeout=120)
    m=re.findall(r'^=> (\w+) (\S+)',r.stdout,re.M); return (m[-1][0],round(float(m[-1][1]),2) if m[-1][1]!='None' else None) if m else ('?',0)
with ThreadPoolExecutor(int(par)) as p: c=collections.Counter(p.map(f,range(1,int(N)+1)))
print(k,t+'T',ex,'|',' '.join(f'{a}:{b}×{n}' for (a,b),n in c.most_common()))
