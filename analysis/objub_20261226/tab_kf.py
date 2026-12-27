# 既定・対照 (種 +10)・x・k・kco の 4T の切り分けの表 (python3 tab_kf.py [1|2|all])。1 = 損得の出た 5 問、2 = 残り 22 問
import json,sys,math,gzip,re,os
from collections import defaultdict
W=sys.argv[1] if len(sys.argv)>1 else 'all'; T=300.
A=['def','defb','x','k','kco']; L='../removeC_20261224/logs/'
P1={'swath2','fiball','dano3_3','neos-4359986-taipa','opt1217'}
R=defaultdict(dict)
for l in open('res_kf.jsonl'):
    r=json.loads(l); a=r['tag'].split('_')[0][2:]
    if W=='1' and r['problem'] not in P1 or W=='2' and r['problem'] in P1: continue
    R[r['problem'],r['seed']-(10 if a=='defb' else 0)][a]=r
ks=sorted(k for k in R if len(R[k])==5); print('5 腕そろった組',len(ks),'/ 途中',len(R)-len(ks))
ok=lambda r:r['result']['status'] in('optimal','infeasible')
tm=lambda r:min(r['result']['time'],T) if ok(r) else T
def note(r):
    p=f"{L}{r['tag']}_{r['problem']}_s{r['seed']}.log.gz"
    if not os.path.exists(p): return 'ログなし'
    s=gzip.open(p,'rt',errors='replace').read()
    c=[len(re.findall(q,s,re.M)) for q in (r'OBJUB: solution .*presolving again',r'OBJUB c: .*; restart$',r'OBJUB o: (?!.*; no)')]
    return ' '.join(f'{n}{v}' for n,v in zip('kco',c) if v)
print('| 問題 | 種 | 既定 秒 | 対照 | x | k | kco | ノード | メモリ MB | 注 |\n|---|---|---|---|---|---|---|---|---|---|')
bad=0
for k in ks:
    d=R[k]; S={d[a]['result']['status'] for a in A if ok(d[a])}; o=[d[a]['result'].get('objective') for a in A]; o=[v for v in o if v is not None and math.isfinite(v)]
    oo=[d[a]['result']['objective'] for a in A if d[a]['result']['status']=='optimal']
    if len(S)>1 or (oo and max(oo)-min(oo)>1e-5*max(1,abs(oo[0]))): bad+=1; print('!! 食い違い',k,S,oo)
    t=[tm(d[a]) for a in A]
    n=[f"{a}: {note(d[a])}" for a in ('x','k','kco') if note(d[a])]+[f"{a}: {d[a]['result']['status']} 解 {d[a]['result'].get('objective')} 下界 {d[a]['result'].get('bound')}" for a in A if not ok(d[a])]+[f"{a} warn {d[a]['result']['warn']}" for a in A if d[a]['result'].get('warn')]
    print(f"| {k[0]} | {k[1]} | {t[0]:.1f} | "+' | '.join(f'{v/t[0]:.2f}' for v in t[1:])+f" | {'/'.join(str(d[a]['result'].get('nodes')) for a in A)} | {'/'.join(str(d[a]['rss_kb']//1024) for a in A)} | {'; '.join(n)} |")
print('食い違い',bad)
Q={1:12.71,2:4.303,3:3.182,4:2.776,5:2.571,6:2.447,7:2.365,8:2.306,9:2.262,10:2.228}
def ci(x):
    n=len(x); m=sum(x)/n
    if n<2: return f"{math.exp(m):.3f}"
    s=math.sqrt(sum((v-m)**2 for v in x)/(n-1)/n); q=Q.get(n-1,2.08)
    return f"{math.exp(m):.3f} [{math.exp(m-q*s):.3f}, {math.exp(m+q*s):.3f}]"
ps=sorted({k[0] for k in ks})
f=lambda k,a:tm(R[k][a]) if a!='2def' else math.sqrt((tm(R[k]['def'])+1)*(tm(R[k]['defb'])+1))-1
print('\n(秒+1) の比の幾何平均、問題を単位にした 95% 区間。2def = 既定と対照の幾何平均')
for a,b in(('defb','def'),('x','def'),('k','def'),('kco','def'),('x','2def'),('k','2def'),('kco','2def'),('k','x'),('kco','k')):
    pm=[]
    for p in ps:
        x=[math.log((f(k,a)+1)/(f(k,b)+1)) for k in ks if k[0]==p]; pm.append(sum(x)/len(x))
    print(f'{a} 対 {b}: {ci(pm)}',('| taipa 抜き '+ci([v for p,v in zip(ps,pm) if 'taipa' not in p])) if any('taipa' in p for p in ps) else '','|',' '.join(f'{p[-8:]}={math.exp(v):.2f}' for p,v in zip(ps,pm)))
print('揺れの大きさ (|log 比| の中央値、既定に対して)',{a:round(sorted(abs(math.log((f(k,a)+1)/(f(k,'def')+1))) for k in ks)[len(ks)//2],3) for a in A[1:]})
print('解けた数',{a:sum(ok(R[k][a]) for k in ks) for a in A},'/',len(ks))
