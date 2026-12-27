"""P58 の外の kcno の比べ。使い方: python3 tab_kb.py <res.jsonl> <T> [ログの置き場]。
比 = kcno / 既定 の秒 (両腕とも時間切れなら 1)。道筋: 節点と目的の値が両腕で同じなら「同」(4T は同じ腕でもふつう変わらない決定的な道筋)。
働き: 列 = 目的が連続の列 1 本、k = 前処理のかけ直し、c = 再スタート、o = 元の問題からやり直し (数字は回数)。"""
import json,gzip,re,sys,math
from pathlib import Path
D=Path(__file__).resolve().parent; T=sys.argv[2]
LOG=Path(sys.argv[3]) if len(sys.argv)>3 else D.parent/'removeC_20261224'/'logs'
R={}; P=[]
for l in open(D/sys.argv[1]):
    r=json.loads(l)
    if not r['tag'].endswith(f'_{T}T'): continue
    R[r['problem'],r['seed'],r['tag'].split('_')[0][2:]]=r
    if r['problem'] not in P: P.append(r['problem'])
def g(x): return '-' if x is None else f'{x:.7g}'
rat={}; sv={}
print('問題 | 種 | 既定: 状態 秒 解 下界 節点 MB | kcno: 同 | 比 | 道筋 | 働き')
for p in P:
    for s in sorted({k[1] for k in R if k[0]==p}):
        a,b=R.get((p,s,'def')),R.get((p,s,'kcno'))
        if not a or not b: continue
        x,y=a['result'],b['result']; ok=lambda q:q['status'] in('optimal','infeasible','unbounded')
        ta,tb=(q.get('time') or r['wall'] for q,r in((x,a),(y,b)))
        ta,tb=min(ta,300),min(tb,300)
        if not ok(x): ta=300
        if not ok(y): tb=300
        q=(tb+1)/(ta+1); same=x.get('nodes')==y.get('nodes') and x.get('objective')==y.get('objective')
        f=LOG/f"{b['tag']}_{p}_s{s}.log.gz"; w='?'
        if f.exists():
            t=gzip.open(f,'rt',errors='replace').read()
            w=('列' if 'OBJUB: column' in t else '')+''.join(f'{n}{c}' for n,c in(('k',t.count('presolving again with the bound')),('c',len(re.findall(r'OBJUB c: new solution.*; restart$',t,re.M))),('o',t.count('solving again from the original problem ('))) if c)
        rat.setdefault(s,{})[p]=(q,w,same)
        for n,z in(('def',x),('kcno',y)): sv[s,n]=sv.get((s,n),0)+ok(z)
        if ok(x) and ok(y) and x['status']=='optimal' and abs(x['objective']-y['objective'])>1e-4*max(1,abs(x['objective'])): w+=' 食い違い!'
        c=lambda z,r,t:f"{z['status'][:7]} {t:.1f} {g(z.get('objective'))} {g(z.get('bound'))} {z.get('nodes')} {(r.get('rss_kb')or 0)//1024}"
        print(f"{p} | {s} | {c(x,a,ta)} | {c(y,b,tb)} | {q:.3f} | {'同' if same else '違'} | {w}")
def gm(v):
    L=[math.log(x) for x in v]; n=len(L)
    if n<2: return f'{n} 問'
    m=sum(L)/n; sd=(sum((x-m)**2 for x in L)/(n-1))**.5/n**.5
    return f'{math.exp(m):.3f} [{math.exp(m-1.96*sd):.3f}, {math.exp(m+1.96*sd):.3f}] ({n} 問)'
for s,d in rat.items():
    print(f'種 {s}: 全部 {gm([v[0] for v in d.values()])}、働きうる {gm([v[0] for v in d.values() if v[1]])}、道筋の違う {gm([v[0] for v in d.values() if not v[2]])}、解けた数 {sv[s,"def"]} → {sv[s,"kcno"]}')
