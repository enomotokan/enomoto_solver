"""比の幅: python3 ci.py 組 [組 ...]。腕どうしの比 (1 秒未満は 1 秒とみなす) の対数の平均と、問題ごとの 2 標準誤差。目的値の食い違いも数える。
「働きうる」は、どれかの腕で LCG のスレッドが解を見つけた問題"""
import collections,gzip,json,math,re,statistics as st,sys
from pathlib import Path
D=Path(__file__).resolve().parent; T=collections.defaultdict(dict); hit=set()
for k in sys.argv[1:]:
    for r in map(json.loads,open(D/f'{k}.jsonl')): T[k,r['p'],r['seed']][r['arm']]=r['result']
    for f in (D/'logs').glob(k+'_*'):
        if any(int(x)>0 for x in re.findall(r'LCGTHREAD: \{.*?"solutions": (\d+)',gzip.open(f,'rt').read())): hit.add(f.name)
F={q for q in T if any(n.startswith(f'{q[0]}_{q[1]}_o') for n in hit)}
s=lambda r:max(1,r['time'] if r['status']=='optimal' else 300)
for nm,Q in (('全部',set(T)),('働きうる',F),('働きえない',set(T)-F)):
    Q=[q for q in Q if len(T[q])==3]
    for a,b in (('on','off'),('on','off2'),('off2','off')):
        x=[math.log(s(T[q][a])/s(T[q][b])) for q in Q]
        if len(x)>1: m=st.mean(x); e=2*st.stdev(x)/len(x)**.5; print(f'{nm} n {len(x)} {a}/{b} {math.exp(m):.3f} ({math.exp(m-e):.3f}〜{math.exp(m+e):.3f})')
print('解けた',{a:sum(v[a]['status']=='optimal' for v in T.values() if a in v) for a in ('off','off2','on')})
for q,v in T.items():
    o=[r['objective'] for r in v.values() if r['status']=='optimal']
    if o and max(o)-min(o)>2.1e-4*max(1,abs(max(o))): print('食い違い',q,o)
    if any(r['status'] not in ('optimal','time_limit') for r in v.values()): print('異常',q,[r['status'] for r in v.values()])
