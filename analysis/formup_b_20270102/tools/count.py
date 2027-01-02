"""256 問で積の束ね P の当たりを数える: python3 count.py 並列 [LP の秒] → count.jsonl (問題ごとに prod.py を別プロセスで、上限つき)。終わった問題は飛ばす。"""
import json,os,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
J=int(sys.argv[1]); tl=sys.argv[2:3]; O='count.jsonl'; done={json.loads(l)['p'] for l in open(O)} if os.path.exists(O) else set()
P=sorted((p for p in open('../probs.txt').read().split() if p not in done),key=lambda p:os.path.getsize(f'../mps/{p}.mps.gz'))
def f(p):
    try: q=subprocess.run([sys.executable,'prod.py',p,*tl],capture_output=True,text=True,timeout=100); r=json.loads(q.stdout.splitlines()[-1]) if q.stdout.strip() else dict(p=p,err=q.stderr[-200:])
    except subprocess.TimeoutExpired: r=dict(p=p,err='timeout')
    open(O,'a').write(json.dumps(r)+'\n'); return r
with ThreadPoolExecutor(J) as E:
    for r in E.map(f,P):
        if r.get('rows') or r.get('err'): print(json.dumps(r),flush=True)
