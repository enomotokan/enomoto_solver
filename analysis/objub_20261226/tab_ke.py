# 既定・kco・kcnoe の 4T の比べの表 (python3 tab_ke.py [res_ke.jsonl] [区切りの秒])
import json,sys,math,gzip,re,os
from collections import defaultdict
F=sys.argv[1] if len(sys.argv)>1 else 'res_ke.jsonl'; T=float(sys.argv[2]) if len(sys.argv)>2 else 300
A=['def','kco','kcnoe']; L='../removeC_20261224/logs/'
R=defaultdict(dict); order=[]
for l in open(F):
    r=json.loads(l); k=(r['problem'],r['seed'])
    if k not in R: order.append(k)
    R[k][r['tag'].split('_')[0][2:]]=r
ok=lambda r:r['result']['status'] in('optimal','infeasible')
tm=lambda r:min(r['result']['time'],T) if ok(r) else T
def note(r):
    p=f"{L}{r['tag']}_{r['problem']}_s{r['seed']}.log.gz"
    if not os.path.exists(p): return 'ログなし'
    s=gzip.open(p,'rt',errors='replace').read()
    tb=[int(x) for x in re.findall(r'bounds taken back (\d+)',s)]
    c=len(re.findall(r'OBJUB c: .*; restart$',s,re.M)); k=len(re.findall(r'OBJUB: solution .*presolving again',s)); o=len(re.findall(r'OBJUB o: (?!.*; no)',s))
    return f"k{k} c{c} o{o}"+(f" 戻した境界 {sum(tb)}" if tb else '')
order.sort()
print('| 問題 | 種 | 既定 秒 | kco 比 | kcnoe 比 | ノード 既定/kco/kcnoe | メモリ MB | 注 |\n|---|---|---|---|---|---|---|---|')
bad=0
for k in order:
    d=R[k]; o=[d[a]['result'].get('objective') for a in A if ok(d[a])]
    if len(o)>1 and max(o)-min(o)>1e-5*max(1,abs(o[0])): bad+=1; print('!! 目的値の食い違い',k,o)
    t=[tm(d[a]) for a in A]
    st=[f"{a}: {d[a]['result']['status']} 解 {d[a]['result'].get('objective')} 下界 {d[a]['result'].get('bound')}" for a in A if not ok(d[a])]
    w=[f"{a} warn {d[a]['result']['warn']}" for a in A if d[a]['result'].get('warn')]
    print(f"| {k[0]} | {k[1]} | {t[0]:.1f} | {t[1]/t[0]:.2f} | {t[2]/t[0]:.2f} | {'/'.join(str(d[a]['result']['nodes']) for a in A)} | {'/'.join(str(d[a]['rss_kb']//1024) for a in A)} | {'; '.join(['kco '+note(d['kco']),'kcnoe '+note(d['kcnoe'])]+st+w)} |")
print('食い違い',bad)
def gm(ks,a,b='def'):
    x=[math.log((tm(R[k][a])+1)/(tm(R[k][b])+1)) for k in ks]; return x
def ci(x):
    n=len(x); m=sum(x)/n
    if n<2: return f"{math.exp(m):.3f}"
    s=math.sqrt(sum((v-m)**2 for v in x)/(n-1)/n)
    q={1:12.71,2:4.303,5:2.571,6:2.447,7:2.365}.get(n-1,2.0)
    return f"{math.exp(m):.3f} [{math.exp(m-q*s):.3f}, {math.exp(m+q*s):.3f}]"
ps=sorted({k[0] for k in order if '_q' not in k[0]})
print('\n問題ごと (種の幾何平均、秒+1) と、問題を単位にした全体')
for a,b in(('kco','def'),('kcnoe','def'),('kcnoe','kco')):
    pm=[]
    for p in ps:
        x=gm([k for k in order if k[0]==p],a,b); pm.append(sum(x)/len(x))
    print(a,'対',b,' '.join(f"{p[-8:]}={math.exp(v):.2f}" for p,v in zip(ps,pm)),'| 全体',ci(pm),'| taipa 抜き',ci([v for p,v in zip(ps,pm) if 'taipa' not in p]))
    for s in(1,2,3): print('   種',s,ci(gm([(p,s) for p in ps],a,b)))
    q=[k for k in order if k[0].startswith('opt1217')]; print('   opt1217 の 5 通り',ci(gm(q,a,b)))
print('解けた数',{a:sum(ok(R[k][a]) for k in order) for a in A},'/',len(order))
print('勝ち負け (1.1 倍)',{a:(sum(tm(R[k][a])*1.1<tm(R[k]['def']) for k in order),sum(tm(R[k][a])>1.1*tm(R[k]['def']) for k in order)) for a in A[1:]})
