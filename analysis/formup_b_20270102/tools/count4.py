"""256 問で族の検出 fam.py の当たりを数える: python3 count4.py 並列 → count4.jsonl (元の形と、HiGHS の前処理の後の 2 通り。1 問 1 通り 100 秒で打ち切り)"""
import json,os,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
O='count4.jsonl'; done={(r['p'],r['form']) for r in map(json.loads,open(O))} if os.path.exists(O) else set()
P=sorted(open('../probs.txt').read().split(),key=lambda p:os.path.getsize(f'../mps/{p}.mps.gz'))
def f(a):
    p,k=a; c=[sys.executable,'fam.py',p,'20','-']+(['pre'] if k=='pre' else [])
    try: q=subprocess.run(c,capture_output=True,text=True,timeout=100); r=json.loads(q.stdout.splitlines()[-1]) if q.stdout.strip() else dict(p=p,err=q.stderr[-200:])
    except subprocess.TimeoutExpired: r=dict(p=p,err='timeout')
    r['form']=k; open(O,'a').write(json.dumps(r)+'\n')
with ThreadPoolExecutor(int(sys.argv[1])) as E: list(E.map(f,[(p,k) for p in P for k in ('raw','pre') if (p,k) not in done]))
