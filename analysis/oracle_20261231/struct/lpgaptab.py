"""lpgap.jsonl の表と群の比べ: python3 lpgaptab.py → lpgap.txt"""
import json, math, re, statistics as st
from pathlib import Path
D = Path(__file__).resolve().parent; ns = {}
for l in (D / "enrich.py").read_text().splitlines():
    if re.match(r"^(U|N|S) = ", l): exec(l, ns)
R = {r["p"]: r for r in map(json.loads, open(D / "lpgap.jsonl"))}; U, N, S = ns["U"], ns["N"], ns["S"]; P = json.load(open(D.parents[1] / "lcggain_20261208" / "p58.json")); P = P if isinstance(P, list) else P.get("p58") or list(P); P = [x if isinstance(x, str) else x["problem"] for x in P]
def pos(d): return {k: max(v, 0) for k, v in d.items()}
for r in R.values():
    if "err" in r: continue
    r["g"] = r["gap"] / max(abs(r["opt"]), abs(r["lp"]), 1e-9); G = max(r["gap"], 1e-9); a, b = pos(r["gr"]), pos(r["gcol"]); T = sum(a.values()) + sum(b.values()) or 1; r["R"] = sum(a.values()) / T; r["row"] = " ".join(f"{k} {100 * v / T:.0f}" for k, v in sorted(a.items(), key=lambda t: -t[1])[:3] if v > .02 * T); r["col"] = " ".join(f"{k} {100 * v / T:.0f}" for k, v in b.items() if v > .02 * T)
    f = r["fracin"]; s = sum(f.values()) or 1; r["fr"] = " ".join(f"{k} {100 * v / s:.0f}" for k, v in sorted(f.items(), key=lambda t: -t[1])[:3])
F = {"LP の値が自明 (行の双対が全部 0、隙間 > 1%)": lambda r: r["g"] > .01 and not r["gr"] and r["R"] == 0, "隙間 >= 30%": lambda r: r["g"] >= .3, "隙間 >= 10%": lambda r: r["g"] >= .1, "隙間 > 1% で 9 割以上が列の側": lambda r: r["g"] > .01 and r["R"] < .1, "隙間 > 1% で連続の列が 9 割以上": lambda r: r["g"] > .01 and r["gcol"]["連続"] >= .9 * r["gap"],
     "隙間 > 1% で行の半分以上が VB・大M・順": lambda r: r["g"] > .01 and sum(max(r["gr"].get(k, 0), 0) for k in ("VB", "大M", "順")) >= .5 * r["gap"], "分数の 0-1 の半分以上が 0.1 未満": lambda r: r["fracB"] > 0 and r["small"] >= .5 * r["fracB"], "目的の係数が 1 種類": lambda r: r["objvals"] == 1, "目的の列が 10 以下": lambda r: 0 < r["obj"] <= 10, "差の 8 割が 5 列以下": lambda r: r["g"] > .01 and r["up80"] <= 5}
def fi(a, n, b, m):
    K = a + b; return sum(math.comb(n, k) * math.comb(m, K - k) for k in range(a, min(n, K) + 1)) / math.comb(n + m, K)
Gs = [[p for p in g if "err" not in R.get(p, {"err": 1})] for g in (U, N, S, P)]
print("| 特徴 | 止まり | 枝多 | 解足 | P58 | p (止まり対 P58) |\n|---|---|---|---|---|---|")
for k, fn in F.items():
    c = [sum(fn(R[p]) for p in g) for g in Gs]; print(f"| {k} | " + " | ".join(f"{a}/{len(g)}" for a, g in zip(c, Gs)) + f" | {fi(c[0], len(Gs[0]), c[3], len(Gs[3])):.3f} |")
print("隙間の中央値", *(f"{n} {100 * st.median(R[p]['g'] for p in g):.1f}%" for n, g in zip(("止まり", "枝多", "解足", "P58"), Gs)))
print("LP が解けない・まだ", [p for g in (U, N, S, P) for p in g if "err" in R.get(p, {"err": 1})])
print("P58 で自明:", [p for p in Gs[3] if F["LP の値が自明 (行の双対が全部 0、隙間 > 1%)"](R[p])])
print("\n| 問題 | LP → 最適 | 隙間 % | 分数の 0-1 (うち < 0.1) | 目的の列 / 種類 | 差の 8 割の列数 | 隙間の元の行 % | 隙間の元の列 % | 分数の列が乗る張った行 % |\n|---|---|---|---|---|---|---|---|---|")
for g, L in (("止まり", U), ("枝多", N), ("解足", S)):
    for p in L:
        r = R.get(p, {"err": "無し"})
        print(f"| {g} {p} | " + (r["err"] + " |" if "err" in r else f"{r['lp']:.6g} → {r['opt']:.6g} | {100 * r['g']:.1f} | {r['fracB']} ({r['small']}) | {r['obj']} / {r['objvals']} | {r['up80']} | {r['row']} | {r['col']} | {r['fr']} |"))
