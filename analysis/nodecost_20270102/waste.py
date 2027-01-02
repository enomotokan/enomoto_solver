"""段ごとの「結果なし」が木の時間の何 % か: 種の平均。python3 waste.py <結果.jsonl> [nc|nc4]。表: 段 | 20 問の平均 | 10% 以上の問題 (種ごとの値) ; 最後に 1 問の合計と「全部なくせたら何倍」"""
import collections as C, json, sys
from parts import load, G
O, A = sys.argv[1], (sys.argv[2:] or ["nc"])[0]
T = C.defaultdict(lambda: C.defaultdict(list)); P = []
for d in map(json.loads, open(O)):
    if d["arm"] != A: continue
    t = load(f"{O}.log/{d['p']}.{A}.s{d['seed']}.txt")[0]; S, N = C.defaultdict(float), C.defaultdict(float)
    for k, v in t.items(): S[G.get(k, k)] += sum(v); N[G.get(k, k)] += v[1]
    w = sum(S.values()) - S["根・再スタート"] - S["終わり"]
    if d["p"] not in P: P.append(d["p"])
    for k in N: T[k][d["p"]].append(100*N[k]/w)
m = lambda v: sum(v)/len(v) if v else 0
for k in sorted(T, key=lambda k: -sum(m(v) for v in T[k].values())):
    if sum(m(v) for v in T[k].values())/len(P) < .2: continue
    print(f"| {k} | {sum(m(v) for v in T[k].values())/len(P):.1f} | " + "、".join(f"{p} {' / '.join(f'{x:.0f}' for x in T[k][p])}" for p in sorted(P, key=lambda p: -m(T[k][p])) if m(T[k][p]) >= 8) + " |")
print("\n合計と全部なくせた時の倍率: " + "、".join(f"{p} {s:.0f}% ({100/(100-s):.2f} 倍)" for p in P for s in [sum(m(T[k][p]) for k in T)]))
