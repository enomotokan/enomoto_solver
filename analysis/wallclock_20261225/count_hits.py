"""秒の区切りに当たった回数を数える: python3 count_hits.py <作業木> <shim.so> <置き場> --probs P58|a,b [--th 1] [--tl 300] [--jobs 4]
`ENOMOTO_MIP_DYNCOUNT=1` の DYNPRE 行 ([判定, 当たり, 半分, 2 倍, 外す]、主 m・サブ MIP s) から、秒の区切りの分を問題ごとに出す (counts_<th>T.jsonl)。"""
import argparse,json,re,sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D=Path(__file__).resolve().parent; MAIN=D.parents[1]
a=argparse.ArgumentParser(); [a.add_argument(x) for x in ('wt','shim','out')]; a.add_argument('--probs',default='P58'); a.add_argument('--th',default='1'); a.add_argument('--tl',type=float,default=300); a.add_argument('--jobs',type=int,default=4); A=a.parse_args(); sys.argv=['x']
sys.path[:0]=[str(D),str(Path(A.wt)/'scripts'),str(MAIN/'analysis/cbcimpl_20261029')]
import run_clock as rc, run_miplib_benchmark as rb, probs
wt=Path(A.wt).resolve(); out=Path(A.out).resolve(); out.mkdir(parents=True,exist_ok=True); shim=Path(A.shim).resolve()
P=list(probs.PROBS) if A.probs=='P58' else A.probs.split(',')
K=re.compile(r'(TIME|SECS|WALL|FJ|FEAS_FJ_EARLY|LMBOOST)')
def go(p):
    g=rc.run(p,'1',out,wt,shim,A.tl*1.3+30,A.tl,rb,dict(_tag=f'_dc{A.th}',ENOMOTO_MIP_DYNCOUNT='1'),th=A.th); d={}; s=None
    for l in rc.read(g):
        if l.startswith('DYNPRE '):
            for k,v in json.loads(l[7:]).items():
                if K.search(k): d[k]=[x+y for x,y in zip(d.get(k,[0]*5),v)]
        elif l.startswith('{"status'): s=json.loads(l)
    return dict(p=p,status=s and s.get('status'),time=s and s.get('time'),hits=d)
with ThreadPoolExecutor(A.jobs) as ex, open(out/f'counts_{A.th}T.jsonl','w') as f:
    T={}
    for r in ex.map(go,P):
        f.write(json.dumps(r)+'\n'); f.flush()
        for k,v in r['hits'].items():
            t=T.setdefault(k,[0,0,0,0,[]]); t[0]+=v[0]; t[1]+=v[1]; t[2]+=v[1]>0; t[3]+=v[2]>0
            if v[1]: t[4].append(f"{r['p']}:{v[1]}/{v[0]}")
print('値 | 判定 | 当たり | 当たった問題 | 半分以上の問題 | 内訳')
for k,t in sorted(T.items(),key=lambda x:-x[1][2]): print(k,t[0],t[1],t[2],t[3],' '.join(t[4][:14]),sep=' | ')
