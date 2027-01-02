"""測りの比: python3 tab.py 組。幾何平均は (秒+1) の比。時間切れは 300 秒で数える。答えの食い違いも調べる"""
import collections,json,math,sys
from pathlib import Path
R=collections.defaultdict(dict)
for r in map(json.loads,open(Path(__file__).parent/f'{sys.argv[1]}.jsonl')): R[r['p'],r['seed']][r['arm']]=r
t=lambda r:min(r['result'].get('time') or 300,300) if r['result']['status'] in('optimal','infeasible') else 300
g=lambda L:math.exp(sum(map(math.log,L))/len(L)) if L else float('nan')
Q=collections.defaultdict(list)
for (p,s),d in sorted(R.items()):
    o=[(a,r['result']['status'],round(t(r),1),r['result'].get('objective'),r['result'].get('bound'),[c for c in r['closed_at'] if c]) for a,r in sorted(d.items())]
    op=[x[3] for x in o if x[1]=='optimal']; bad=len(op)>1 and max(op)-min(op)>2.1e-4*max(1,abs(op[0])) or any(x[4] is not None and y-x[4]<-1e-5*max(1,abs(y)) for x in o for y in op)
    for a in d:
        if a!='off' and 'off' in d: Q[a].append((t(d[a])+1)/(t(d['off'])+1)); 
    print(p,s,*o,'← 食い違い' if bad else '')
for a,L in Q.items(): print(a,'/off n',len(L),'比 %.3f'%g(L),'速い',sum(x<.9 for x in L),'遅い',sum(x>1.1 for x in L))
