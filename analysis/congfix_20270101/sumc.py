"""P58 の線 (c) のまとめ: python3 sumc.py → 4T の c4 (×1 の種 1〜3・q1・q2)・c8 (q3〜q6)・d4 を合わせ、並びごと・問題ごとの秒の比 (+1 秒の幾何平均) を、締まりが出た組と何も変わっていない組 (4T の揺れだけ) に分けて出す。時間切れの blp-ar98 は解と下界の勝敗"""
import json, math
from collections import defaultdict
T = defaultdict(dict)
for f in ("c4", "d4", "c8"):
    for l in open(f + ".jsonl"): r = json.loads(l); T[r["problem"], r["var"], f][{"d": "d"}.get(r["arm"], "c")] = r
R = {k: (v["d"], v["c"]) for k, v in T.items() if len(v) == 2}
lr = lambda a, b: math.log((min(b["time"], b["tl"]) + 1) / (min(a["time"], a["tl"]) + 1))
def f(L): m = sum(L) / len(L); s = (sum((x - m) ** 2 for x in L) / max(len(L) - 1, 1) / len(L)) ** .5; return f"{math.exp(m):.3f} (±1 誤差 {math.exp(m - s):.3f}〜{math.exp(m + s):.3f}、{len(L)})"
hit = lambda b: sum(b["cf"]) > 0
print("誤答の候補", [k for k, (a, b) in R.items() if a["status"] == b["status"] == "optimal" and abs(a["objective"] - b["objective"]) > 1.01e-4 * max(1, abs(a["objective"]))])
for name, sel in (("全部", lambda b: True), ("締まりが出た組", hit), ("何も変わっていない組", lambda b: not hit(b))):
    by, pp = defaultdict(list), defaultdict(list)
    for (p, v, t), (a, b) in R.items():
        if t != "d4" and sel(b): by["×1" if v.isdigit() else v].append(lr(a, b)); (v[0] == "q") and pp[p].append(lr(a, b))
    print(f"## {name}\n 並び:", "  ".join(f"{k} {f(by[k])}" for k in sorted(by))); print(" q1〜q6 の組", f([x for k in by if k[0] == "q" for x in by[k]])); print(" 問題平均の平均", f([sum(L) / len(L) for L in pp.values()]))
    print(" 問題:", "  ".join(f"{p} {math.exp(sum(L) / len(L)):.3f}({len(L)})" for p, L in pp.items()))
for p in ("blp-ar98",):
    for s in ("objective", "bound"):
        L = [(k[1], k[2], (b[s] - a[s]) * (1 if s == "objective" else -1)) for k, (a, b) in R.items() if k[0] == p and a[s] and b[s]]
        print(p, s, "良い", sum(x[2] < 0 for x in L), "悪い", sum(x[2] > 0 for x in L), [(v, t, round(x, 2)) for v, t, x in L])
