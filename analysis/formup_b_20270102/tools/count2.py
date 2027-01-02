"""行の束の最小値の行を 256 問で数える: python3 count2.py 並列 → count2.jsonl。行 100・3 回・束 40・列の上限 900、1 問 90 秒まで。最適値は solu の =opt= だけ使う。"""
import json,os,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
S='/home/user/enomoto_solver/analysis/coll2017_20261219/raw/miplib2017-v38.solu'; opt={l.split()[1]:l.split()[2] for l in open(S) if l.startswith('=opt=')}; O='count2.jsonl'; done={json.loads(l)['p'] for l in open(O)} if os.path.exists(O) else set()
P=sorted((p for p in open('../probs.txt').read().split() if p not in done and p in opt),key=lambda p:os.path.getsize(f'../mps/{p}.mps.gz')); print('対象',len(P),flush=True)
def f(p):
    try: q=subprocess.run([sys.executable,'rowblk.py',p,opt[p],'100','3','40'],capture_output=True,text=True,timeout=90,env=os.environ|dict(NCX='900')); l=[l for l in q.stdout.splitlines() if l.startswith('JSON')]; r=json.loads(l[0][5:]) if l else dict(p=p,err=(q.stderr or q.stdout)[-200:])
    except subprocess.TimeoutExpired: r=dict(p=p,err='timeout')
    open(O,'a').write(json.dumps(r)+'\n')
with ThreadPoolExecutor(int(sys.argv[1])) as E: list(E.map(f,P))
