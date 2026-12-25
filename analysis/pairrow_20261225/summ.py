"""res*.jsonl の集計: python3 summ.py <1|4> [def の札] [pr の札]。比は pr ÷ def の (秒 + 10)、種の幾何平均 → 問題の幾何平均、
区間は問題で引き直す bootstrap (1 万回、種 0) の 95%。P58 は道筋の変わらない 51 問を比 1 と数えた値も出す。
「同じ道筋 = 1」は、両腕とも解けて状態・ノード数・目的値が同じ組を比 1 としたもの。時間切れは上限の秒で数える。
一部の問題だけに足した種は選びの偏りになるので、全問にそろった種だけの行を主に見る"""
import glob,json,math,os,random,sys
D=os.path.dirname(os.path.abspath(__file__)); th=sys.argv[1]; A=sys.argv[2] if len(sys.argv)>2 else 'def'; B=sys.argv[3] if len(sys.argv)>3 else 'pr'
R={}
for f in sorted(glob.glob(D+'/res*.jsonl')):
    for r in map(json.loads,open(f)): R[r['tag'],r['problem'],r['seed']]=r
P58=set(json.load(open(D+'/sets.json'))['p58']); K=sorted({(p,s) for t,p,s in R if t==A+th and (B+th,p,s) in R})
sec=lambda r:min(r['result'].get('time') or r['tl'],r['tl']) if r['result'].get('status') in('optimal','infeasible') else r['tl']
g=lambda x,k:x['result'].get(k)
def same(a,b): return g(a,'status')==g(b,'status')=='optimal' and g(a,'nodes')==g(b,'nodes') and abs(g(a,'objective')-g(b,'objective'))<=1e-9*(1+abs(g(a,'objective')))
def gm(v): return math.exp(sum(v)/len(v))
def line(n,L,pad=0):
    if not L: return
    v=list(L.values())+[0.0]*pad; rg=random.Random(0); b=sorted(gm(rg.choices(v,k=len(v))) for _ in range(10000))
    print(f'| {n} | {len(v)} | {gm(v):.3f} | [{b[250]:.3f}, {b[9750]:.3f}] |')
def per(ks,eq):
    d={}
    for p,s in ks:
        a,b=R[A+th,p,s],R[B+th,p,s]; d.setdefault(p,[]).append(0.0 if eq and same(a,b) else math.log((sec(b)+10)/(sec(a)+10)))
    return {p:sum(v)/len(v) for p,v in d.items()}
bad=[]
print('| 問題 | 種 | 状態 def/pr | 秒 def/pr | ノード | 目的値 | 下界 |\n|---|---|---|---|---|---|---|')
f=lambda x:'-' if x is None else f'{x:.8g}'
for p,s in K:
    a,b=R[A+th,p,s],R[B+th,p,s]
    print(f"| {p} | {s} | {g(a,'status')}/{g(b,'status')} | {sec(a):.1f}/{sec(b):.1f} | {g(a,'nodes')}/{g(b,'nodes')}{' 同じ' if same(a,b) else ''} | {f(g(a,'objective'))}/{f(g(b,'objective'))} | {f(g(a,'bound'))}/{f(g(b,'bound'))} |")
    if g(a,'status')==g(b,'status')=='optimal' and abs(g(a,'objective')-g(b,'objective'))>1e-6*(1+abs(g(a,'objective'))): bad.append((p,s))
print('\n目的値の食い違い:',bad or 'なし','\n\n| 組 | 問題 | 比 (秒+10) | 95% |\n|---|---|---|---|')
for eq in (False,True):
    e=' (同じ道筋 = 1)' if eq else ''
    q=per([k for k in K if k[0] in P58],eq)
    line('P58 の変わる問題'+e,q); line('P58 全体に直す'+e,q,58-len(q) if q else 0)
    x={p:v for p,v in q.items() if p not in('mc11','timtab1','noswot')}; line('P58 全体、mc11・timtab1・noswot 抜き'+e,x,55-len(x) if x else 0)
    x={p:v for p,v in q.items() if p!='10teams'}; line('P58 全体、10teams 抜き'+e,x,57-len(x) if x else 0)
    X=[k for k in K if k[0] not in P58]; C=set.intersection(*[{s for p,s in X if p==q} for q in {p for p,_ in X}]) if X else set()
    line('当てはまる問題 (P58 以外)'+e,per(X,eq)); line(f'同、全問にそろった種 {sorted(C)} だけ'+e,per([k for k in X if k[1] in C],eq) if C else {})
