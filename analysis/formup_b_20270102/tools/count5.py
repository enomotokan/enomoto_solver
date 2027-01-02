"""256 問で多重の大 M の束ね multi.py の当たりを数える: python3 count5.py 並列 → count5.jsonl (1 問 100 秒で打ち切り)"""
import json,os,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
O='count5.jsonl'; done={json.loads(l)['p'] for l in open(O)} if os.path.exists(O) else set(); P=sorted(open('../probs.txt').read().split(),key=lambda p:os.path.getsize(f'../mps/{p}.mps.gz'))
def f(p):
    try: q=subprocess.run([sys.executable,'multi.py',p,'20'],capture_output=True,text=True,timeout=100); r=json.loads(q.stdout.splitlines()[-1]) if q.stdout.strip() else dict(p=p,err=q.stderr[-200:])
    except subprocess.TimeoutExpired: r=dict(p=p,err='timeout')
    open(O,'a').write(json.dumps(r)+'\n')
with ThreadPoolExecutor(int(sys.argv[1])) as E: list(E.map(f,[p for p in P if p not in done]))
