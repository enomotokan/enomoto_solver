import json,sys
R=[json.loads(l) for l in open(sys.argv[1] if len(sys.argv)>1 else 'codeeq.jsonl')]; print('問題',len(R),'誤り',[(r['p'],r['err'][:80]) for r in R if 'err' in r]); k=lambda r,q:r.get(q,0)
for q in('eq2','dec','amb','le2'): print(q,sum(k(r,q)>0 for r in R))
print('mid',[(r['p'],r['mid']) for r in R if k(r,'mid')],'dec_big',[(r['p'],r['dec_big']) for r in R if k(r,'dec_big')])
for r in R:
    if any(k(r,q) for q in('eq2','dec','amb','le2')):
        f=lambda q:'-' if q not in r else (f"{r[q][0]:.6g}" if r[q][1]=='Optimal' else r[q][1][:6]); print(f"{r['p']:30s} eq2 {k(r,'eq2')} ({k(r,'eq2_rows')}行) dec {k(r,'dec')} ({k(r,'dec_rows')}) amb {k(r,'amb')} ({k(r,'amb_rows')}) le2 {k(r,'le2')} ({k(r,'le2_rows')}) LP {f('lp0')} -> {f('lpE')} -> {f('lpA')} 最適 {r.get('opt')}")
