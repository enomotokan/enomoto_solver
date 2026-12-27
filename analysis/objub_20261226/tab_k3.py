# 既定・対照 (種 +10)・k3 の 4T・300 秒の表 (python3 tab_k3.py)
import json,math,gzip,os
from collections import defaultdict
from k3_work import work,L
T=300.; A=['def','defb','k3']; N={'dano3_3','swath2','bienst2'}   # N = 数えで k3 が働かなかった側
R=defaultdict(dict)
for l in open('res_k3.jsonl'):
    r=json.loads(l); a=r['tag'].split('_')[0][1:]; R[r['problem'],r['seed']-(10 if a=='defb' else 0)][a]=r
ks=sorted(k for k in R if len(R[k])==3); print('3 腕そろった組',len(ks),'/ 途中',len(R)-len(ks),'版',{r['src'] for d in R.values() for r in d.values()})
g=lambda r,k:(r.get('result') or {}).get(k)
ok=lambda r:g(r,'status') in('optimal','infeasible')
tm=lambda r:min(g(r,'time'),T) if ok(r) else T
bad=0; wk={}
print('| 問題 | 種 | 既定 秒 | 対照 秒 | k3 秒 | ノード | メモリ MB | k3 の働き | 時間切れの解 / 下界 |\n|---|---|---|---|---|---|---|---|---|')
for k in ks:
    d=R[k]; S={g(d[a],'status') for a in A if ok(d[a])}; oo=[g(d[a],'objective') for a in A if g(d[a],'status')=='optimal']
    tol=lambda v:1e-5*max(1,abs(v))
    if len(S)>1 or (oo and max(oo)-min(oo)>tol(oo[0])): bad+=1; print('!! 食い違い',k,S,oo)
    # 証明した値と、時間切れの腕の解・下界の矛盾 (最小化)
    if oo:
        for a in A:
            o,b=g(d[a],'objective'),g(d[a],'bound')
            if (o is not None and o<min(oo)-tol(oo[0])) or (b is not None and b>max(oo)+tol(oo[0])): bad+=1; print('!! 矛盾 (最大化の問題なら見直す)',k,a,o,b,oo)
    f=f"{L}{d['k3']['tag']}_{k[0]}_s{k[1]}.log.gz"; w=wk[k]=work(f) if os.path.exists(f) else {}
    n=[f"{a}: {g(d[a],'status')} {g(d[a],'objective')} / {g(d[a],'bound')}" for a in A if not ok(d[a])]+[f"{a} warn {g(d[a],'warn')}" for a in A if g(d[a],'warn')]
    print(f"| {k[0]} | {k[1]} | "+' | '.join(f'{tm(d[a]):.1f}' for a in A)+f" | {'/'.join(str(g(d[a],'nodes')) for a in A)} | {'/'.join(str(d[a]['rss_kb']//1024) for a in A)} | {' '.join(f'{x}{int(v)}' for x,v in w.items() if x!='目的の列' and v)} | {'; '.join(n)} |")
print('食い違い',bad)
Q=[0,12.71,4.303,3.182,2.776,2.571,2.447,2.365,2.306,2.262,2.228,2.201,2.179,2.160,2.145,2.131,2.120,2.110,2.101,2.093,2.086]
def ci(x):
    n=len(x); m=sum(x)/n
    if n<2: return f"{math.exp(m):.3f}"
    s=math.sqrt(sum((v-m)**2 for v in x)/(n-1)/n); q=Q[min(n-1,20)]
    return f"{math.exp(m):.3f} [{math.exp(m-q*s):.3f}, {math.exp(m+q*s):.3f}]"
def tab(name,val,c):
    f=lambda k,a:val(R[k][a])+c if a!='2def' else math.sqrt((val(R[k]['def'])+c)*(val(R[k]['defb'])+c))
    print('\n'+name)
    for a,b in(('defb','def'),('k3','def'),('k3','defb'),('k3','2def')):
        pm={}
        for p in sorted({k[0] for k in ks}):
            x=[math.log(f(k,a)/f(k,b)) for k in ks if k[0]==p]; pm[p]=sum(x)/len(x)
        W={p:v for p,v in pm.items() if p not in N}
        big=('neos-4359986-taipa','supportcase20')
        print(f"{a} 対 {b}: 働く側 {len(W)} 問 {ci(list(W.values()))} | taipa・supportcase20 抜き {ci([v for p,v in W.items() if p not in big])}")
        if b=='2def' or a=='defb': print('   ',' '.join(f'{p.split("-")[-1] if p.startswith("neos") else p}={math.exp(v):.2f}' for p,v in pm.items()))
tab('(秒+1) の比 (種の幾何平均を問題 1 つと数え、問題を単位にした 95% 区間。時間切れは 300 秒)',tm,1)
tab('(秒+10) の比',tm,10)
tab('最大メモリの比',lambda r:r['rss_kb'],0)
print('\n時間切れ',{a:sum(not ok(R[k][a]) for k in ks) for a in A},'/',len(ks))
