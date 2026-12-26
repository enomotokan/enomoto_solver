"""PAIRROW の切・入・ecn の集計: python3 summ.py <4|1>。比は 切 ÷ 入・ecn ÷ 入 の (秒 + 10)、1 より大きいと入が速い。種の幾何平均 → 問題の幾何平均、
区間は問題で引き直す bootstrap (1 万回、種 0) の 95%。時間切れは 600 秒。両方時間切れの組は秒の比が 1 になるので、解と下界を別に出す"""
import json,math,os,random,sys
D=os.path.dirname(os.path.abspath(__file__)); th=sys.argv[1]; R={}
for r in map(json.loads,open(f'{D}/../res_onoff_t{th}.jsonl')): R[r['problem'],r['seed'],r['tag'][:-1]]=r['result']|{'tl':r['tl']}
ok=lambda x:x.get('status') in('optimal','infeasible'); sec=lambda x:min(x['time'],x['tl']) if ok(x) else x['tl']; PR=list(dict.fromkeys(p for p,_,_ in R)); A=('off','in','ecn')
odd=[(k,x.get('status')) for k,x in R.items() if x.get('status') not in('optimal','time_limit')]
S=lambda p:sorted({s for q,s,_ in R if q==p}); f=lambda x:'-' if x is None else f'{x:.7g}'
print('| 問題 | 種 | 切 秒 | 入 秒 | ecn 秒 | ノード 切/入/ecn |\n|---|---|---|---|---|---|')
for p in PR:
    for s in S(p):
        X=[R.get((p,s,a)) for a in A]; print(f'| {p} | {s} | '+' | '.join('-' if not x else f'{sec(x):.1f}' if ok(x) else '時間切れ' for x in X)+' | '+'/'.join('-' if not x else str(x.get('nodes')) for x in X)+' |')
g=lambda v:math.exp(sum(v)/len(v))
def rat(a):
    K=[(p,s) for p,s,b in R if b=='in' and (p,s,a) in R]; q={}
    for p,s in K: q.setdefault(p,[]).append(math.log((sec(R[p,s,a])+10)/(sec(R[p,s,'in'])+10)))
    n=[sum(ok(R[p,s,b]) for p,s in K) for b in (a,'in')]; o=[sum(ok(R[p,s,x]) and not ok(R[p,s,y]) for p,s in K) for x,y in ((a,'in'),('in',a))]
    return {p:sum(v)/len(v) for p,v in q.items()},q,n,o,K
for a,n_ in (('off','切'),('ecn','ecn')):
    m,q,n,o,K=rat(a)
    if not m: continue
    rg=random.Random(0); v=list(m.values()); b=sorted(g(rg.choices(v,k=len(v))) for _ in range(10000))
    print(f'\n{n_} ÷ 入: {len(v)} 問 {len(K)} 組、{g(v):.3f} [{b[250]:.3f}, {b[9750]:.3f}]、解けた走り {n_} {n[0]}・入 {n[1]} (片方だけ {o[0]} 対 {o[1]})')
    for p in m: print(f'  {p} {math.exp(m[p]):.3f} (種ごと '+' '.join(f'{math.exp(x):.2f}' for x in q[p])+')'+(f'、これを抜くと {g([y for r,y in m.items() if r!=p]):.3f}' if len(m)>1 else ''))
print('\n両方時間切れの組 (解 / 下界):')
for p in PR:
    for s in S(p):
        X={a:R[p,s,a] for a in A if (p,s,a) in R}
        if 'in' in X and any(a!='in' and not ok(X[a]) and not ok(X['in']) for a in X): print(f'  {p} 種 {s}: '+'、'.join(f"{a} {f(x.get('objective'))} / {f(x.get('bound'))}" for a,x in X.items()))
bad=[(p,s) for p in PR for s in S(p) for v in [[R[p,s,a]['objective'] for a in A if (p,s,a) in R and R[p,s,a].get('status')=='optimal']] if v and max(v)-min(v)>1e-6*(1+abs(v[0]))]
print('最適と言った目的値の食い違い (同じ種の中):',bad or 'なし','/ ほかの状態:',odd or 'なし')
