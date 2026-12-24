"""机上の見積もり: 固定した問題を初めの τ 秒だけ解き、残り 300−τ 秒は既定を回したら、300 秒の目的値はどうなるか: python3 tier_short.py [res_tier.jsonl]
値 = min(gap の腕の τ 秒までの解, org の腕の (300−τ) 秒までの解)。渡した解で org が良くなる分 (近傍探索・打ち切り値) も、枝の揺れも数えない。
gap の腕の τ 秒は前処理と根の LP のやり直しを含む (求解器の中で試すなら要らない分)。矛盾が τ 秒より前に分かれば、失うのはその秒だけ。
差 = 最良値との相対差。良い・悪い = org の 300 秒の値から 0.1% を超えて動いたもの。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; G = {"__file__": str(D / "tier_sum.py")}
exec((D / "tier_sum.py").read_text().split("C = collections.Counter()")[0], G)  # 集計の関数だけ使う (main_inc = 本体の解だけの列)
INF = float("inf"); R = []
for r in map(json.loads, open(D / G["F0"])):
    if r.get("error") or "gap" not in r: continue
    p, b, z = r["problem"], r["best"], {a: r[a]["objective"] for a in ("org", "gap")}
    k = 1 if all(v is None or v >= b - 1e-6 * max(1, abs(b)) for v in z.values()) else -1
    I = {}
    for a in z:
        i = G["main_inc"](p, a, r[a]["inc"])[0]; off = z[a] - i[-1][1] if i and z[a] is not None else 0.0
        I[a] = [(t, k * (v + off)) for t, v, _ in i]
    at = lambda a, t: min((v for u, v in I[a] if u <= t), default=INF)
    e = lambda v: INF if v == INF else max(0.0, v - k * b) / max(1, abs(b), abs(v))
    inf = r["gap"]["time"] if r["gap"]["status"] == "infeasible" else INF
    R.append((p, e(at("org", 300.5)), {t: (e(min(at("gap", t), at("org", 300.5 - min(t, inf)))), min(t, inf)) for t in (3, 10, 30, 60, 100)}))
f = lambda x: "解なし" if x == INF else f"{x:.2%}"
print("問題 | org | " + " | ".join(f"τ={t}" for t in R[0][2]))
for p, o, d in sorted(R, key=lambda x: -min(x[1], 9) + min(min(v for v, _ in x[2].values()), 9)): print(p, "|", f(o), "|", " | ".join(f(v) for v, _ in d.values()))
for t in R[0][2]:
    g = [(p, d[t][0], o) for p, o, d in R]
    print(f"τ={t}: 良い {sum(v < o - 1e-3 for _, v, o in g)} 悪い {sum(v > o + 1e-3 for _, v, o in g)} {[p + ' ' + f(o) + '→' + f(v) for p, v, o in g if v > o + 1e-3]} 使う秒の和 {sum(d[t][1] for _, _, d in R):.0f}")
