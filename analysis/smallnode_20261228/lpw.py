"""木の分離で残ったカットの重さ: 既定と「木の分離なし」の node diag から、ノードの LP 1 回の行・反復・µs と、分離の秒を比べる。
python3 lpw.py <結果.jsonl> …   値は種の中央値。重み増し = 既定の LP の秒 − 既定の LP の回数 × 分離なしの 1 回の秒"""
import json,re,sys,statistics as st
D={}
for f in sys.argv[1:]:
    for l in open(f):
        d=json.loads(l)
        if d['diag'] and d['arm'] in('def','nosep'):
            m=re.search(r'nodes (\d+) node LPs (\d+) mean rows ([\d.]+) iters \d+ \(([\d.]+)/LP\) LP secs ([\d.]+) sep rounds (\d+) added (\d+) node cut secs ([\d.]+)',d['diag'][-1])
            if m: D[d['p'],d['seed'],d['tl'],d['arm']]=[float(x) for x in m.groups()]+[d['time']]
print('| 問題 | 組 | 行 既定/なし | 反復/LP | µs/LP | 重み増し秒 | 分離の秒 | 既定の全体の秒 |\n|---|---|---|---|---|---|---|---|')
for p in dict.fromkeys(k[0] for k in D):
    R=[]
    for (q,s,t,a),v in D.items():
        w=D.get((q,s,t,'nosep'))
        if q==p and a=='def' and w: R.append((v[2],w[2],v[3],w[3],v[4]/v[1]*1e6,w[4]/w[1]*1e6,v[4]-v[1]*w[4]/w[1],v[7],v[8]))
    if R:
        m=[st.median(c) for c in zip(*R)]
        print(f'| {p} | {len(R)} | {m[0]:.1f}/{m[1]:.1f} | {m[2]:.1f}/{m[3]:.1f} | {m[4]:.0f}/{m[5]:.0f} | {m[6]:.2f} | {m[7]:.2f} | {m[8]:.1f} |')
