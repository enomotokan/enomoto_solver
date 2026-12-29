"""lose_1t_share5.md を res_s5.jsonl から作る (リポジトリの根から: python3 analysis/rel240g_20261228/lose_1t.py)"""
import json
R={(r['problem'],r['perm'],r['solver']):r for r in map(json.loads,open('analysis/rel240g_20261228/res_s5.jsonl')) if r['th']==1 and r['gap']==1e-4}
S=lambda r:r['status'] in('optimal','infeasible'); t=lambda r:min(r['time'],600) if S(r) else 600
f=lambda r:f"{r['time']:.1f}" if S(r) else '時間切れ'
c=lambda x,y:(t(x)+10)/(t(y)+10)
P=sorted({k[0] for k in R}); G=lambda p:[R[p,q,s] for q in(0,240) for s in('ours','highs')]
o=['''# 分担 5 の 1T: 負けた問題と、並べ替えで大きく遅れた問題

版 `2d4d39de54`、1T、600 秒、種 1、相対ギャップ 1e-4、各 1 回 (`res_s5.jsonl`)。比はどれも (秒 + 10) の比で、時間切れは 600 秒とする。1 回ずつなので、小さい差は揺れと区別できない。原因はまだ調べていない。

## 1. 負けた問題 (どちらかの並びで ENOMOTO / HiGHS の比が 1.1 を超えた)

| 問題 | 元: ENOMOTO | 元: HiGHS | 比 | 並べ替え: ENOMOTO | 並べ替え: HiGHS | 比 | ノード 元 (E / H) | ノード 並べ替え (E / H) |
|---|---|---|---|---|---|---|---|---|''']
L=[(max(c(a[0],a[1]),c(a[2],a[3])),p,a) for p in P for a in[G(p)]]
for m,p,a in sorted(L,key=lambda x:-x[0]):
    if m>1.1:o.append(f"| {p} | {f(a[0])} | {f(a[1])} | {c(a[0],a[1]):.2f} | {f(a[2])} | {f(a[3])} | {c(a[2],a[3]):.2f} | {a[0]['nodes']} / {a[1]['nodes']} | {a[2]['nodes']} / {a[3]['nodes']} |")
o.append('''
- 両方の並びで 1.1 を超えたのは neos-911970・neos-4413714-turia・beasleyC3 の 3 問。
- HiGHS だけが解けたのは brazil3 の元の並び (520.6 秒)。ENOMOTO の下界は、両方の並びとも 20 で止まった (HiGHS は 24、最適値 24)。

## 2. 並べ替えで大きく遅れた問題 (ENOMOTO の並べ替え / 元の比が 1.5 を超えた)

| 問題 | ENOMOTO 元 | ENOMOTO 並べ替え | 比 | HiGHS 元 | HiGHS 並べ替え | 比 | ENOMOTO のノード 元 → 並べ替え |
|---|---|---|---|---|---|---|---|''')
for m,p,a in sorted(((c(a[2],a[0]),p,a) for _,p,a in L),key=lambda x:-x[0]):
    if m>1.5:o.append(f"| {p} | {f(a[0])} | {f(a[2])} | {m:.2f} | {f(a[1])} | {f(a[3])} | {c(a[3],a[1]):.2f} | {a[0]['nodes']} → {a[2]['nodes']} |")
o.append('''
- n2seq36q は、元の並びでは根で終わり、並べ替えでは木に入った。HiGHS も同じ向きに遅い。
- neos-1122047 は、どちらの並びでも木に入らずに終わっているので、遅れは根までの間にある。
- 逆に速くなったのは fastxgemm-n2r6s0t2 (450.7 → 206.4 秒)。

## 3. どちらも時間切れの問題のうち、解か下界が HiGHS より悪かったもの

どれも最小化。解は「E / H」、差は |解の差| / max(|解|) で 1% 以上か片方だけ解なしの行、または下界の差が 1% 以上の行だけ。

| 問題 | 並び | 解 (E / H) | 下界 (E / H) | 悪いもの |
|---|---|---|---|---|''')
for p in P:
    for n,q in(('元',0),('並べ替え',240)):
        x,y=R[p,q,'ours'],R[p,q,'highs']
        if S(x) or S(y): continue
        k=[]; a,b=x['objective'],y['objective']
        if b is not None and (a is None or a-b>.01*max(abs(a),abs(b))): k.append('解')
        d,e=x['bound'],y['bound']
        if e-d>.01*max(abs(d),abs(e),1e-9): k.append('下界')
        g=lambda v:'なし' if v is None else f'{v:.7g}'
        if k:o.append(f"| {p} | {n} | {g(a)} / {g(b)} | {g(d)} / {g(e)} | {'・'.join(k)} |")
open('analysis/rel240g_20261228/lose_1t_share5.md','w').write('\n'.join(o)+'\n')
