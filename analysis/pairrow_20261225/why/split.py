"""23 問を、足したものの種類 (fire_applied.json) で分けて比を出す: split.py。衝突の組だけの問題は `e` にすると切と同じ道筋なので、
`e` に狭めたときの値は、同値の出た問題の比だけを残して残りを 1 と数えて見積もる。比と区間の作り方は summ.py と同じ (全問にそろった種だけ)"""
import glob,json,math,random
F=json.load(open('../fire_applied.json')); P58=set(json.load(open('../sets.json'))['p58']); R={}
for f in sorted(glob.glob('../res*.jsonl')):
    for r in map(json.loads,open(f)): R[r['tag'],r['problem'],r['seed']]=r
sec=lambda r:min(r['result'].get('time') or r['tl'],r['tl']) if r['result'].get('status') in('optimal','infeasible') else r['tl']
ok=lambda r:r['result'].get('status') in('optimal','infeasible')
gm=lambda v:math.exp(sum(v)/len(v))
def ci(v): rg=random.Random(0); b=sorted(gm(rg.choices(v,k=len(v))) for _ in range(10000)); return f'{gm(v):.3f} [{b[250]:.3f}, {b[9750]:.3f}]'
T={}
for th,S in (('1',(1,2,3)),('4',(1,2))):
    d={}
    for t,p,s in R:
        if t=='def'+th and p not in P58 and s in S and ('pr'+th,p,s) in R: d.setdefault(p,{})[s]=(R[t,p,s],R['pr'+th,p,s])
    T[th]=d
cls=lambda p:'同値' if F.get(p,{}).get('equiv',0)+F.get(p,{}).get('fix',0)>0 else '衝突だけ' if F.get(p,{}).get('edges_max',0)>0 else 'なし'
q={th:{p:sum(math.log((sec(b)+10)/(sec(a)+10)) for a,b in v.values())/len(v) for p,v in d.items()} for th,d in T.items()}
print('| 問題 | 種類 | 同値/組 | 1T 比 | 1T 秒 切→入 | 4T 比 | 4T 秒 切→入 |\n|---|---|---|---|---|---|---|')
ps=lambda th,p:' '.join(f'{sec(a):.0f}→{sec(b):.0f}' for _,(a,b) in sorted(T[th].get(p,{}).items()))
for p in sorted(q['1'],key=lambda p:q['1'][p]): print(f"| {p} | {cls(p)} | {F.get(p,{}).get('equiv')}/{F.get(p,{}).get('edges_max')} | {math.exp(q['1'][p]):.3f} | {ps('1',p)} | {math.exp(q['4'].get(p,0)):.3f} | {ps('4',p)} |")
print('\n| 組 | 問題 | 1T | 4T | 解けた数 1T 切/入 | 4T 切/入 |\n|---|---|---|---|---|---|')
def row(n,keep,ones=False):
    c=[]
    for th in '14':
        v=[x if keep(p) else 0.0 for p,x in q[th].items() if keep(p) or ones]; c.append(ci(v))
    k=[f"{sum(ok(a) for p,v in T[th].items() if keep(p) or ones for a,b in v.values())}/{sum(ok(b if keep(p) else a) for p,v in T[th].items() if keep(p) or ones for a,b in v.values())}" for th in '14']
    print(f"| {n} | {sum(keep(p) for p in q['1'])} | {c[0]} | {c[1]} | {k[0]} | {k[1]} |")
row('いまの既定 (全部)',lambda p:True)
row('同値の出た問題',lambda p:cls(p)=='同値')
row('衝突の組だけの問題',lambda p:cls(p)=='衝突だけ')
row('衝突だけ、swath2・neos-1396125 抜き',lambda p:cls(p)=='衝突だけ' and p not in('swath2','neos-1396125'))
row('`e` に狭めた見積もり (衝突だけの問題を 1)',lambda p:cls(p)=='同値',True)
