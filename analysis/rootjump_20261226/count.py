"""shadow2.jsonl の数え: 種 1・既定の腕で、埋めた割合の大きい問題と、第 2 段の腕で根の値が変わった組。python3 count.py"""
import json
from pathlib import Path
D={(r['p'],r['s'],r['arm']):r for r in map(json.loads,open(Path(__file__).with_name('shadow2.jsonl')))}
def end(r): return r['seq'][-1][0]+r['root']-r['seq'][0][0] if r.get('seq') else None
v=[r for (p,s,a),r in D.items() if s==1 and a=='def']; ok=[r for r in v if r.get('seq')]; g=[r for r in ok if r.get('cutoff') is not None]
G={r['p']:(end(r)-r['root'])/(r['cutoff']-r['root']) for r in g}
print('問題',len(v),'値あり',len(ok),'値なし',[r['p'] for r in v if not r.get('seq')],'刈りの上限なし',[r['p'] for r in ok if r.get('cutoff') is None])
for t in (.05,.02,.01): print('埋めた割合',t,'以上',sum(x>=t for x in G.values()),[p for p,x in G.items() if x>=t])
b=[r['p'] for r in ok if r.get('tree_lb') is not None and end(r)>r['tree_lb']+1e-6*abs(end(r))]; print('100 ノードの木の下界を超えた',len(b),b)
m=max(ok,key=lambda r:sum(q[3] for q in r['seq'][1:])/r['root_sec']); print('足した LP の秒 ÷ 根の段の秒の最大',m['p'],round(sum(q[3] for q in m['seq'][1:])/m['root_sec'],3))
for (p,s,a),r in sorted(D.items()):
    h=D.get((p,s,'h3'))
    if a=='def' and h and h.get('root')!=r.get('root'): print('第2段の腕で変わる',p,s,'def',r.get('root'),'→',end(r),'| h3',h.get('root'),'→',end(h))
