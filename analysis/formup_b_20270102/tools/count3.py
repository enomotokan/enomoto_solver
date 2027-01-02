"""行の束の行が、当方の根のカットの後でも残るかを見る: python3 count3.py 並列 → count3.jsonl。
count2.jsonl で 5% 以上閉じた問題だけ。行 100・3 回・束 40 で作った MPS と元を、1T・NODE_LIMIT=1・上限 60 秒・種 1 で解き、根の終わりの下界を並べる (下界の比べなので並列でよい。秒は目安)。"""
import json,os,subprocess,sys,gzip,shutil
from concurrent.futures import ThreadPoolExecutor
W='/home/user/enomoto_solver'; R=[json.loads(l) for l in open('count2.jsonl')]; O='count3.jsonl'; done={json.loads(l)['p'] for l in open(O)} if os.path.exists(O) else set()
H=[r for r in R if r.get('log') and (r['log'][-1][0] or 0)>=5 and r['p'] not in done]; print('対象',len(H),flush=True)
env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}|dict(OPENBLAS_NUM_THREADS='1',PYTHONPATH=W+'/python',ENOMOTO_MIP_NODE_LIMIT='1',ENOMOTO_T_MIP_SEED='1')
def ours(f):
    q=subprocess.run([sys.executable,W+'/analysis/rel240g_20261228/worker.py','ours',f,'60','1','1e-4'],env=env,capture_output=True,text=True,errors='replace',cwd='/',timeout=200); l=[l for l in q.stdout.splitlines() if l.startswith('{')]; return json.loads(l[-1]) if l else dict(status='crash',err=q.stderr[-200:])
def f(r):
    p=r['p']; d=os.path.abspath('rbm'); a=f'{d}/{p}.orig.mps'; b=f'{d}/{p}.rb.mps'
    try:
        q=subprocess.run([sys.executable,'rowblk.py',p,str(r['opt']),'100','3','40',b],capture_output=True,text=True,timeout=120,env=os.environ|dict(NCX='900')); j=json.loads([l for l in q.stdout.splitlines() if l.startswith('JSON')][0][5:])
        shutil.copyfileobj(gzip.open(f'../mps/{p}.mps.gz'),open(a,'wb')); o,n=ours(a),ours(b); g=lambda v: None if v.get('bound') is None or r['opt']==r['lp0'] else round(100*(v['bound']-r['lp0'])/(r['opt']-r['lp0']),1)
        k=dict(p=p,opt=r['opt'],lp0=r['lp0'],lp1=j['lp'],bad=j['bad'],work=j['work'],orig=o,rb=n,g=(g(o),g(n)))
    except Exception as e: k=dict(p=p,err=repr(e)[-200:])
    for x in (a,b):
        if os.path.exists(x): os.remove(x)
    open(O,'a').write(json.dumps(k)+'\n')
with ThreadPoolExecutor(int(sys.argv[1])) as E: list(E.map(f,H))
