"""測り (直列・腕を交互に): python3 meas.py 組 → <組>.jsonl。組: hit4 (当たった問題と束ねた rd、4T・300 秒・種 1〜3、切・入)、
p58t4・p58t1 (P58、300 秒・種 1、切・入・切 (対照)。並びは問題ごとに回す)。済んだ走は飛ばす。MPS の置き場は環境変数 MPS。
計測中の印 <git dir>/measuring を置き、終わりに消す"""
import json,os,subprocess,sys
from pathlib import Path
D=Path(__file__).resolve().parent; W=D.parents[1]; k=sys.argv[1]; M=Path(os.environ['MPS']); ON=dict(ENOMOTO_MIP_KNOWCLOSE='1')
p58=json.load(open(W/'analysis/lcggain_20261208/p58.json'))
if k=='hit4': J=[(p,a,s,4) for s in (1,2,3) for i,p in enumerate(os.environ['HIT'].split(',')) for a in (('off','on') if (i+s)%2 else ('on','off'))]
else:
    A=('off','on','off2'); th=int(k[-1]); P=os.environ['ONLY'].split(',') if os.environ.get('ONLY') else p58
    J=[(p,A[(i+j)%3],1,th) for i,p in enumerate(P) for j in range(3)]
o=D/f'{k}.jsonl'; done={(r['p'],r['arm'],r['seed'],r['th']) for r in map(json.loads,open(o))} if o.exists() else set()
mk=Path(subprocess.run(['git','rev-parse','--absolute-git-dir'],cwd=W,capture_output=True,text=True).stdout.strip())/'measuring'
mk.write_text(f'pid {os.getpid()}\nwhat knowclose {k}\n')
try:
    for p,a,s,t in J:
        if (p,a,s,t) not in done: subprocess.run([sys.executable,str(D/'go.py'),k,a,str(s),str(t),'300',str(next(M.glob(p+'.mps*')))]+([f'{x}={y}' for x,y in ON.items()] if a=='on' else []))
finally: mk.unlink()
print('ALLDONE',k)
