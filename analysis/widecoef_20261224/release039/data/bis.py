"""先端 (libM) にあって 0.3.8 の候補にない札を 1 つずつ 0 にし、残った誤答の種が誤答に戻る札を探す"""
import re,subprocess,os,json,sys
from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/690987479085/scratchpad/'
def knobs(d):
    t=subprocess.run(['grep','-rhoE',r'"ENOMOTO_[A-Z0-9_]+"',S+d+'/src'],capture_output=True,text=True).stdout
    return set(re.findall(r'"(\w+)"',t))
K=sorted(knobs('wtn')-knobs('wtq')); print(len(K),'札',flush=True)
SEED=['9311455','9341020','9311483','9311677','9340340','9340343','9310435','9310825','9311034','9340153','9341094']
def run(k,lib='libM'):
    e={a:b for a,b in os.environ.items() if not a.startswith('ENOMOTO_')}; e.update(PYTHONPATH=S+lib+'/python',ENOMOTO_MIP_THREADS='1',ENOMOTO_MIP_REL_GAP='1e-9')
    if k: e[k]='0'
    try: r=subprocess.run([sys.executable,S+'wtn/analysis/midfuzz_20261225/wone2.py','small',*SEED],env=e,capture_output=True,text=True,timeout=120).stdout
    except subprocess.TimeoutExpired: return k,None
    return k,{(q:=json.loads(l))['seed']:(q['status'],q['obj']) for l in r.splitlines() if l.startswith('{')}
b=run('')[1]; c=run('','libY')[1]
for s in b: print(s,'先端',b[s],'候補',c.get(s))
d=lambda x,y:x is None or x[0]!=y[0] or abs((x[1] or 0)-(y[1] or 0))>1e-5*(1+abs(y[1] or 0))
with ThreadPoolExecutor(2) as ex:
    for k,r in ex.map(run,K):
        if r is None: print(k,'時間切れ'); continue
        h=[(s,r.get(s)) for s in b if d(r.get(s),b[s])]
        if h: print(k,h,flush=True)
print('end')
