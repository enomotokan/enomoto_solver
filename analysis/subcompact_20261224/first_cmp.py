"""first_run.py の結果の比べ: python3 first_cmp.py first_s.jsonl [札の比べる方 (既定 on)]
同じサブ MIP (自由列の数が同じ組) の解の値を種ごとに比べ、問題ごとに 入が良い / 悪い / 同じ の数、解なしの数、ノード数の平均。最後に問題ごとの向きの符号検定。"""
import json, math, sys
from collections import defaultdict
B = sys.argv[2] if len(sys.argv) > 2 else "on"; D = {(r["p"], r["s"], r["tag"]): r for r in map(json.loads, open(sys.argv[1]))}
G = defaultdict(list); skip = 0
for (p, s, t), a in D.items():
    if t != "off" or (p, s, B) not in D: continue
    b = D[p, s, B]
    if "free" not in a or "free" not in b: skip += 1; continue
    if a["free"] != b["free"]: skip += 1; continue
    G[p].append((a, b))
v = lambda r: math.inf if r["obj"] is None else r["obj"]; T = [0, 0]; W = [0, 0, 0]
print("| 問題 | 自由列 | 良・悪・同じ | 解なし 切・入 | ノードの平均 切・入 | 解の値の中央値 切・入 |\n|---|---|---|---|---|---|")
for p, l in sorted(G.items()):
    c = [0, 0, 0]
    for a, b in l:
        x, y = v(a), v(b); c[2 if x == y or abs(x - y) <= 1e-9 * abs(x) else 0 if y < x else 1] += 1
    W = [i + j for i, j in zip(W, c)]
    if c[0] + c[1] == 0: continue
    T[0] += c[0] > c[1]; T[1] += c[0] < c[1]; m = lambda k: sorted(v(x[k]) for x in l)[len(l) // 2]
    print(f"| {p} | {l[0][0]['free']} | {c[0]}・{c[1]}・{c[2]} | {sum(a['obj'] is None for a, _ in l)}・{sum(b['obj'] is None for _, b in l)} | {sum(a['n'] for a, _ in l) / len(l):.0f}・{sum(b['n'] for _, b in l) / len(l):.0f} | {m(0):.6g}・{m(1):.6g} |")
pv = lambda x, y: min(1, 2 * sum(math.comb(x + y, i) for i in range(min(x, y) + 1)) / 2 ** (x + y))
print(f"\n組: 入が良い {W[0]}・悪い {W[1]}・同じ {W[2]} (比べられない組 {skip})、p = {pv(*W[:2]):.4f}\n問題: 良い {T[0]}・悪い {T[1]}、p = {pv(*T):.4f}")
