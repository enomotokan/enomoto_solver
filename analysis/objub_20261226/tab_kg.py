"""既定と kql3h の組の表: python3 tab_kg.py 結果.jsonl... (問題ごとに秒・上下界・ノード・MB。目的値の食い違いも見る)"""
import json, math, sys
R={}
for f in sys.argv[1:]:
    for l in open(f): r=json.loads(l); R[r['problem'],r['seed'],r['tag'][1:].split('_')[0],r['threads']]=r
def s(r):
    x=r['result']; t=x['time'] if x.get('time') is not None else r['wall']
    return (f"{t:.1f}" if x['status'] not in('time_limit',) else '切れ')+f" | {x.get('objective')} | {x.get('bound')} | {x.get('nodes')} | {(r['rss_kb'] or 0)//1024}"
print('| 問題 (スレッド) | 種 | 腕 | 秒 | 解 | 下界 | ノード | MB |\n|---|---|---|---|---|---|---|---|'); G={}; V={}
for (p,sd,a,th) in sorted(R,key=lambda k:(k[3],k[0],k[1],k[2])):
    r=R[p,sd,a,th]; print(f"| {p} ({th}T) | {sd} | {a} | {s(r)} |"); x=r['result']
    if x['status'] in('optimal','infeasible'): V.setdefault(p.split('_q')[0],[]).append(x['objective'] if x['status']=='optimal' else 'inf')
    if a=='kql3h' and (p,sd,'def',th) in R:
        d=R[p,sd,'def',th]; f=lambda r:min(r['result'].get('time') or r['wall'],r['tl'])+10
        G.setdefault((p.split('_q')[0],th),[]).append((f(r)/f(d),(r['rss_kb'] or 1)/(d['rss_kb'] or 1)))
print('\n(秒+10) とメモリの kql3h / 既定 の幾何平均 (時間切れは制限の秒):'); al={}
for (p,th),v in sorted(G.items()):
    g=[math.exp(sum(math.log(q[i]) for q in v)/len(v)) for i in(0,1)]; al.setdefault(th,[]).append(g); print(f"  {p} {th}T ({len(v)} 組): {g[0]:.3f} メモリ {g[1]:.3f}")
for th,v in al.items(): print(f"  全体 {th}T ({len(v)} 問): "+' '.join(f"{math.exp(sum(math.log(g[i]) for g in v)/len(v)):.3f}" for i in(0,1)))
bad=[p for p,v in V.items() if len({x if x=='inf' else round(x,6) for x in v})>1 and ('inf' in v or max(v)-min(v)>1e-6*max(1,abs(v[0])))]
print('食い違い',bad or 'なし')
