"""手元の外の問題を決める (結果を見る前に決めた手順): python3 extpick.py coll.json 置き場 {list|pick}
list: MIPLIB 2017 collection から、256 問に無い・最適値あり・非零 100 万以下・札 general_linear・組 (group) ごとに 1 問 (乱数の種 1)
pick: そのうち、つり合いの行 (等式、右辺 0、下限 0 の列だけ、入りも出も 1 列以上で計 3 列以上、両側とも 0-1 か変数の上限つき) が行の 1 割以上の問題から、乱数の種 1 で並べて出す
追記: 指示子の制約 (札 indicator) は ENOMOTO が読めないので外した。足りない分は、組ごと 2 問 (PER=2) にして同じ手順で補う"""
import json, sys, random, os
R = json.load(open(sys.argv[1])); H = set(open(os.path.dirname(os.path.abspath(__file__)) + "/../reform_20261229/1_flowsplit/names.txt").read().split()); D = sys.argv[2]
def num(x):
    try: return float(x)
    except ValueError: return None
C = [r for r in R if r[0] not in H and "general_linear" in r[2] and "indicator" not in r[2] and "infeasible" not in r[2] and num(r[1][10]) is not None and "*" not in r[1][10] and (num(r[1][7]) or 1e9) <= 1e6]
random.Random(1).shuffle(C); g = {}; L = []; M = int(os.environ.get("PER", 1))
for r in C:
    k = r[1][9]
    if k not in ("", "–") and g.get(k, 0) >= M: continue
    g[k] = g.get(k, 0) + 1; L.append(r[0])
if sys.argv[3] == "list": print("\n".join(L)); sys.exit()
from blk import *
import numpy as np
T = []
for p in L:
    f = f"{D}/{p}.mps"
    if not os.path.exists(f): continue
    try: h = load(f); a = arrays(h); RR = rows_of(a)
    except Exception as e: print(p, "読めない", repr(e)[:60], file=sys.stderr); continue
    B = (a["integ"] != 0) & (a["lb"] == 0) & (a["ub"] == 1); vub = np.zeros(a["n"], bool)
    for c, v in RR:
        if len(c) == 2 and B[c].any(): vub[c] = True
    q = sum(a["rl"][i] == 0 == a["ru"][i] and len(c) >= 3 and (v > 0).any() and (v < 0).any() and (a["lb"][c] == 0).all() and (B | vub)[c[v > 0]].any() and (B | vub)[c[v < 0]].any() for i, (c, v) in enumerate(RR)); T.append((p, int(q), len(RR)))
json.dump(T, open(D + "/bal_rows.json", "w")); U = sorted(p for p, q, m in T if q >= .1 * m); random.Random(1).shuffle(U); print(len(L), "問中", len(T), "を調べ、当てはまる", len(U), file=sys.stderr); print("\n".join(U))
