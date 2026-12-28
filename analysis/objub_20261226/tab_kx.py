"""kql3h の確かめ直し (12.27 節の後) の表: python3 tab_kx.py res_kx.jsonl"""
import json,math,sys
R={}
for l in open(sys.argv[1]): r=json.loads(l); R[r['problem'],r['seed'],'k' if 'kql3h' in r['tag'] else 'd']=r
gm=lambda x: math.exp(sum(map(math.log,x))/len(x)); t=lambda r:min(r['result'].get('time') or r['wall'],r['tl'])
print('| 問題 | 秒 (既定 → kql3h、種 1 / 2) | (秒+10) の比 | メモリの比 | 終わり | 目的値 |\n|---|---|---|---|---|---|'); G={}; M={}
for p in dict.fromkeys(k[0] for k in R):
    P=[(R[p,s,'d'],R[p,s,'k']) for s in (1,2) if (p,s,'d') in R and (p,s,'k') in R]
    G[p]=gm([(t(b)+10)/(t(a)+10) for a,b in P]); M[p]=gm([b['rss_kb']/a['rss_kb'] for a,b in P])
    print(f"| {p} | "+' / '.join(f"{t(a):.1f}→{t(b):.1f}" for a,b in P)+f" | {G[p]:.3f} | {M[p]:.3f} ({' / '.join('%.1f→%.1f'%(a['rss_kb']/2**20,b['rss_kb']/2**20) for a,b in P)} GB) | "+' '.join(a['result']['status'][:5]+'→'+b['result']['status'][:5] for a,b in P)+' | '+' '.join(sorted({f"{x['result']['objective']:.10g}" for q in P for x in q if x['result']['status']=='optimal'}))+' |')
W=[p for p in G if 'timok' not in p]; print(f"得の 4 問: 秒 {gm([G[p] for p in W]):.3f}、メモリ {gm([M[p] for p in W]):.3f}")
