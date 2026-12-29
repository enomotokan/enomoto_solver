"""README 8 節、後から見た分け方: 札が上限を縮めた・飛ばした組 (残り < 上限) と、何も変えていない組で最初の解の (秒+10) の比を分ける。
python3 tab_hard_act.py res_hard_1T.jsonl res_hard2.jsonl"""
import gzip,json,math,random,re,sys
R={}
for f in sys.argv[1:]:
    for l in open(f): r=json.loads(l); R[r['problem'],r['seed'],r['threads'],r['tag'].split('_')[0]]=r
ft=lambda r: r['result'].get('first_solution_time')
f0=lambda r: min(r['tl'],r['tl'] if ft(r) is None else ft(r))
gm=lambda v: math.exp(sum(map(math.log,v))/len(v)); random.seed(1)
for t in (1,4):
    for act in (1,0):
        G={}; n=nn=d=u=0
        for (p,s,th,a) in sorted(R):
            if th!=t or a!='hfs' or s>2: continue
            x,y=R[p,s,t,'hdef'],R[p,s,t,'hfs']
            L=re.findall(r'FJSTALL:.*?([\d.]+) left \(cap ([\d.]+)\)',gzip.open(f'../removeC_20261224/logs/hfs_{t}T_{p}_s{s}.log.gz','rt',errors='replace').read())
            if any(float(l)<float(c) for l,c in L)!=bool(act): continue
            n+=1
            if ft(x) is None and ft(y) is None: nn+=1; continue
            d+=ft(y) is None; u+=ft(x) is None
            G.setdefault(p,[]).append((f0(y)+10)/(f0(x)+10))
        v=[gm(z) for z in G.values()]; B=sorted(gm(random.choices(v,k=len(v))) for _ in range(10000)) if v else [0]*10000
        print(f"{t}T {'札が縮めた' if act else '何も変えていない'}: {n} 組 (両腕とも解なし {nn})、解の出た {len(v)} 問の比 "+(f"{gm(v):.3f} [{B[250]:.3f}, {B[9749]:.3f}]" if v else '-')+f"、落とした {d}・拾った {u}")
        print('   ',' '.join(f"{p}={'/'.join(f'{z:.3f}' for z in q)}" for p,q in G.items()))
