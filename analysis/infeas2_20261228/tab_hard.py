"""README 8 節の本計測の表: python3 tab_hard.py res_hard_1T.jsonl res_hard_4T.jsonl ... [--seeds 3-10] (最初の解の時刻、最後の値、解けた数、落とした組・拾った組)"""
import gzip,json,math,os,random,sys
A=sys.argv[1:]; SD=range(1,3)
if '--seeds' in A: i=A.index('--seeds'); a,b=map(int,A[i+1].split('-')); SD=range(a,b+1); A=A[:i]+A[i+2:]
R={}
for f in A:
    for l in open(f):
        r=json.loads(l); assert r['result']['status'] not in('crash','hang'),r
        R[r['problem'],r['seed'],r['tag'].split('_')[0],r['threads']]=r
gm=lambda x: math.exp(sum(map(math.log,x))/len(x))
ft=lambda r: r['result'].get('first_solution_time')
f0=lambda r: min(r['tl'],ft(r) if ft(r) is not None else r['tl'])
s0=lambda r: '-' if ft(r) is None else f"{ft(r):.0f}"
ob=lambda r: '-' if ft(r) is None else f"{r['result']['objective']:.7g}"
def fired(p,s,t):
    f=f'../removeC_20261224/logs/hfs_{t}T_{p}_s{s}.log.gz'
    return '?' if not os.path.exists(f) else str(gzip.open(f,'rt',errors='replace').read().count('FJSTALL:'))
def sign(a,b): n=a+b; return min(1,2*sum(math.comb(n,k) for k in range(max(a,b),n+1))/2**n) if n else 1
random.seed(1); D=U=0; opt={}
for t in (1,4):
    G={}; d=u=0; so=[0,0]
    print(f"\n{t}T\n| 問題 | 最初の解の秒 (既定 → 札、種ごと) | (秒+10) の比 | 最後の値 (既定 → 札) | 終わり | 札の行 |\n|---|---|---|---|---|---|")
    for p in sorted({k[0] for k in R}):
        P=[(s,R[p,s,'hdef',t],R[p,s,'hfs',t]) for s in SD if (p,s,'hdef',t) in R and (p,s,'hfs',t) in R]
        if not P: continue
        G[p]=gm([(f0(b)+10)/(f0(a)+10) for _,a,b in P])
        for _,a,b in P:
            d+=ft(a) is not None and ft(b) is None; u+=ft(a) is None and ft(b) is not None
            for k,r in enumerate((a,b)):
                x=r['result']; so[k]+=x['status'] in('optimal','infeasible')
                if x['status'] in('optimal','infeasible'): opt.setdefault(p,set()).add('inf' if x['status']=='infeasible' else round(x['objective'],4))
        print(f"| {p} | "+' / '.join(f"{s0(a)}→{s0(b)}" for _,a,b in P)+f" | {G[p]:.3f} | "+' / '.join(f"{ob(a)}→{ob(b)}" for _,a,b in P)+' | '+' '.join(a['result']['status'][:4]+'→'+b['result']['status'][:4] for _,a,b in P)+' | '+'/'.join(fired(p,s,t) for s,_,_ in P)+' |')
    if G:
        v=list(G.values()); B=sorted(gm(random.choices(v,k=len(v))) for _ in range(10000))
        print(f"{len(v)} 問: 最初の解の比 {gm(v):.3f} [{B[250]:.3f}, {B[9749]:.3f}]、落とした組 {d}・拾った組 {u}、解けた数 {so[0]} → {so[1]}"); D+=d; U+=u
print(f"\n全部で 落とした組 {D}・拾った組 {U}、符号検定 (両側) p = {sign(D,U):.3f}"); print('最適値の食い違い',{p:v for p,v in opt.items() if len(v)>1} or 'なし')
