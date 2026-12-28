# bppc8-09・timok の切り分けの表: python3 tab_kq.py 結果.jsonl 札の頭 腕... (最初の腕 = 基準。対照 defb は種 -10)
import json,math,sys
from itertools import product
F,H,*A=sys.argv[1:]; T=300.; R={}
for l in open(F):
    r=json.loads(l); a=r['tag'].split('_')[0][len(H):]; R[r['problem'],r['seed']-(10 if a=='defb' else 0),a]=r
g=lambda r,k:r['result'].get(k); ok=lambda r:g(r,'status') in('optimal','infeasible'); tm=lambda r:min(g(r,'time'),T) if ok(r) else T
print('本数',len(R),'版',{r['src'] for r in R.values()}); q={9:2.262,5:2.571,4:2.776,3:3.182,2:4.303,1:12.71}
for p in sorted({k[0] for k in R}):
    S=sorted({k[1] for k in R if k[0]==p and all((p,k[1],a) in R for a in A)}); print('\n##',p,'種',S)
    oo=[g(R[p,s,a],'objective') for s in S for a in A if g(R[p,s,a],'status')=='optimal']
    print('食い違い',bool(oo) and max(oo)-min(oo)>1e-5*max(1,abs(oo[0])),'証明した値',sorted({round(o,7) for o in oo}))
    for a in A:
        rs=[R[p,s,a] for s in S]; print(f'{a:5}','秒',' '.join(f'{tm(r):6.1f}' for r in rs),'| 時間切れ',sum(not ok(r) for r in rs),'| 中央値',round(sorted(map(tm,rs))[len(rs)//2],1),'| MB',' '.join(str(r['rss_kb']//1024) for r in rs),'| ノード',' '.join(str(g(r,'nodes')) for r in rs))
    n=len(S)
    for a in A[1:]:
        for nm,f in(('秒+10',lambda r:tm(r)+10),('メモリ',lambda r:r['rss_kb'])):
            x=[math.log(f(R[p,s,a])/f(R[p,s,A[0]])) for s in S]; m=sum(x)/n; e=q[n-1]*math.sqrt(sum((v-m)**2 for v in x)/(n-1)/n)
            print(f'  {a} / {A[0]} {nm}: {math.exp(m):.3f} [{math.exp(m-e):.3f}, {math.exp(m+e):.3f}]',end='')
        w=sum((tm(R[p,s,a])>tm(R[p,t,A[0]]))+.5*(tm(R[p,s,a])==tm(R[p,t,A[0]])) for s,t in product(S,S))/n/n
        print(f' 遅い組の割合 {w:.2f}')
