"""dcsec.py の集計: python3 dcsum.py ファイル 前 後 [上限]。問題ごとに種の幾何平均の比、全体は問題の幾何平均と t の 95% 区間"""
import json,sys,math,collections,statistics as st
f,A,B=sys.argv[1:4]; TL=float(sys.argv[4]) if len(sys.argv)>4 else 300
g=collections.defaultdict(dict)
for r in map(json.loads,open(f)): g[r['p'],r['seed']][r['arm']]=r
P=collections.defaultdict(list)
for (p,s),d in g.items():
    if A in d and B in d: P[p].append((d[A],d[B]))
T,M=[],[]
for p,v in P.items():
    ok=[sum(x[i]['status']=='optimal' for x in v) for i in (0,1)]; t=st.mean(math.log((min(b['time'],TL)+1)/(min(a['time'],TL)+1)) for a,b in v); m=st.mean(math.log(b['rss']/a['rss']) for a,b in v); T.append(t); M.append(m)
    gm=lambda i,k:math.exp(st.mean(math.log(max(x[i][k] or 0,1)) for x in v))
    print(f"| {p} | {len(v)} | {ok[0]}/{len(v)} → {ok[1]}/{len(v)} | {gm(0,'time'):.1f} → {gm(1,'time'):.1f} | {math.exp(t):.2f} | {gm(0,'nodes'):.0f} → {gm(1,'nodes'):.0f} | {gm(0,'rss'):.0f} → {gm(1,'rss'):.0f} |")
def ci(x):
    n=len(x); 
    if n<2: return ''
    m,s=st.mean(x),st.stdev(x)/math.sqrt(n); q={11:2.201,10:2.228,5:2.571}.get(n-1,1.96+2.4/(n-1)+3/(n-1)**2); return f"{math.exp(m):.3f} [{math.exp(m-q*s):.3f}, {math.exp(m+q*s):.3f}] ({n} 問)"
print('秒の比 (1 秒ずらし)',ci(T)); print('RSS の比',ci(M))
bad=[(k,[(a,r['obj']) for a,r in d.items()]) for k,d in g.items() if len({round(r['obj'],4) for r in d.values() if r['status']=='optimal'})>1]; print('目的値の食い違い',bad)
