"""lp_pre.py の結果の集計: python3 lp_ana.py。Netlib は問題ごとに 4 組の最小の和、大きい LP は 2 回の最小の相乗平均 (問題で引き直す bootstrap 95% 区間)。"""
import json, math, random
from pathlib import Path
D = Path(__file__).resolve().parent; L = lambda f: [json.loads(l) for l in open(D / f)]
def ci(v):
    R = random.Random(1); g = lambda x: math.exp(sum(x) / len(x)); b = sorted(g(R.choices(v, k=len(v))) for _ in range(5000))
    return "%.3f [%.3f, %.3f]" % (g(v), b[125], b[4874])
def cmp(T, O, name, lo):
    for a in ("all", "lrow0", "lrow1"):
        P = [p for p in T["def"] if p in T[a] and T["def"][p] >= lo]; r = {p: T[a][p] / T["def"][p] for p in P}
        bad = [p for p in O["def"] if len({x for y in ("def", a) for x in O[y].get(p, {None})}) > 1 and (None in O[a].get(p, {None}) or max(O[a][p] | O["def"][p]) - min(O[a][p] | O["def"][p]) > 1e-6 * (1 + abs(min(O["def"][p]))))]
        print(name, a, "%d 問 (%.2g 秒以上)" % (len(P), lo), ci([math.log(x) for x in r.values()]), "合計 %.2f→%.2f" % (sum(T["def"][p] for p in P), sum(T[a][p] for p in P)), "1.1 倍より:", " ".join("%s×%.2f(%.2f)" % (p, r[p], T["def"][p]) for p in sorted(P, key=r.get) if not 1 / 1.1 < r[p] < 1.1) or "なし", "目的値の違い:", bad or "なし")
T = {}; O = {}; st = set()
for r in L("res_lp_netlib.jsonl"):
    for p, t, s, o in r["rows"]: T.setdefault(r["a"], {}); T[r["a"]][p] = min(t, T[r["a"]].get(p, 9e9)); O.setdefault(r["a"], {}).setdefault(p, set()).add(o); st.add(s)
print("netlib の状態", st); cmp(T, O, "netlib", 0); cmp(T, O, "netlib", 0.01)
T = {}; O = {}; I = {}; st = {}
for r in L("res_lp_big.jsonl"):
    a, p = r["a"], r["p"]; st[r["status"]] = st.get(r["status"], 0) + 1
    if r["status"] != "optimal": print("最適でない", p, a, r["i"], r["status"]); continue
    T.setdefault(a, {}); T[a][p] = min(r["t"], T[a].get(p, 9e9)); O.setdefault(a, {}).setdefault(p, set()).add(r["obj"]); I.setdefault(p, {}).setdefault(a, set()).add(tuple(r["iters"]))
print("大きい LP の状態", st); cmp(T, O, "big", 0); cmp(T, O, "big", 1)
print("反復の列が腕で違う問題", {p: {a: sorted(x) for a, x in v.items()} for p, v in I.items() if len({frozenset(x) for x in v.values()}) > 1} or "なし")
