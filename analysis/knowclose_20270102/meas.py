"""測り (直列・腕を交互に): python3 meas.py 組 → <組>.jsonl。組: hit4 (当たった問題と束ねた rd、4T・300 秒・種 1〜3、切・入)、end4 (同じ形で ENOMOTO_MIP_KNOWEND の切・入)、
p58t4・p58q4 (並べ替え q1・q2、MPS の隣の perm/)・p58t1 (P58、300 秒・種 1、切・入・切 (対照)。並びは問題ごとに回す)。済んだ走は飛ばす。MPS の置き場は環境変数 MPS。
環境変数 SEC (秒) を過ぎたら走の切れ目で止まる (同じ命令で続きから)。計測中の印 <git dir>/measuring を置き、終わりに消す"""
import json,os,subprocess,sys,time
from pathlib import Path
D=Path(__file__).resolve().parent; W=D.parents[1]; k=sys.argv[1]; M=Path(os.environ['MPS']).parent/'perm' if k=='p58q4' else Path(os.environ['MPS']); E=dict(off='d',off2='d',on='1d')
p58=json.load(open(W/'analysis/lcggain_20261208/p58.json'))
if k in ('hit4','end4'): J=[(p,a,s,4) for s in (1,2,3) for i,p in enumerate(os.environ['HIT'].split(',')) for a in (('off','on') if (i+s)%2 else ('on','off'))]
else:
    A=('off','on','off2'); th=int(k[-1]); P=os.environ['ONLY'].split(',') if os.environ.get('ONLY') else p58
    if k=='p58q4':  # 並べ替え q1・q2: p58t4 のどれかの腕で LCG のスレッドが解を見つけた問題だけ (直しが働くのは LCG 自身の解の後だけ)
        import gzip,re
        hit=lambda p:any(int(x)>0 for f in (D/'logs').glob(f'p58t4_{p}_*') for x in re.findall(r'LCGTHREAD: \{.*?"solutions": (\d+)',gzip.open(f,'rt').read()))
        P=[f'{p}_{q}' for q in ('q1','q2') for p in p58 if hit(p)]
    J=[(p,A[(i+j)%3],1,th) for i,p in enumerate(P) for j in range(3)]
o=D/f'{k}.jsonl'; done={(r['p'],r['arm'],r['seed'],r['th']) for r in map(json.loads,open(o))} if o.exists() else set()
mk=Path(subprocess.run(['git','rev-parse','--absolute-git-dir'],cwd=W,capture_output=True,text=True).stdout.strip())/'measuring'
mk.write_text(f'pid {os.getpid()}\nwhat knowclose {k}\n')
t0=time.time(); full=True
try:
    for p,a,s,t in J:
        if time.time()-t0>float(os.environ.get('SEC','inf')): full=False; break
        if (p,a,s,t) not in done: subprocess.run([sys.executable,str(D/'go.py'),k,a,str(s),str(t),'300',str(next(f for d in (M,M.parent/'perm') for f in d.glob(p+'.mps*')))]+(['ENOMOTO_MIP_KNOWCLOSE=d','ENOMOTO_MIP_KNOWEND='+str(int(a=='on'))] if k=='end4' else ['ENOMOTO_MIP_KNOWCLOSE='+E[a]])+(['ENOMOTO_MIP_REORDER=0'] if p[-3:] in ('_q1','_q2') else []))
finally: mk.unlink()
print('ALLDONE' if full else 'PART',k)
