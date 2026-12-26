#!/usr/bin/env python3
"""desk_pre.jsonl の集計。腕ごとに 1 欄: LP の解を切った節点の割合 / 行き止まりを LP の前に見つけたダイブ (省けた LP の数) / 手間 (元の伝播の倍)
何も出なければ「·」。後半は、2 文字の衝突・係数強化で変わったもの"""
import json
from pathlib import Path
A = ["pre", "prea", "pres", "chain", "chaina", "learn", "proof", "pagg"]
D = [json.loads(l) for l in open(Path(__file__).with_name("desk_pre.jsonl"))]; D.sort(key=lambda d: d["p"])
O = [l.strip() for l in open(Path(__file__).with_name("list30.txt"))]; D.sort(key=lambda d: O.index(d["p"]))
print("| 問題 | 節点 | LP の行き止まり | " + " | ".join(A) + " |\n|" + "---|" * (len(A) + 3))
cnt = {a: [0, 0] for a in A}
for d in D:
    b = d["base"]; N = max(1, b["nodes"]); s = []
    for a in A:
        r = d["res"][a]
        if not d["info"][a]["rows"]: s.append("-"); continue
        x, v = r.get("xcut", 0), r["dv"]; cnt[a][0] += x > 0; cnt[a][1] += v[0] > 0
        s.append((f'{x/N:.1%} / {v[0]} ({v[3]}) / ' if x or v[0] else "· / ") + f'{r["work"]/max(1,b["work"]):.1f}')
    print(f'| {d["p"]} | {b["nodes"]} | {b["ends"]["inf"]} | ' + " | ".join(s) + " |")
print("LP の解を切った問題の数・行き止まりを見つけた問題の数:", cnt)
print("\n2 文字の衝突 [行, 組, 元の行 1 本にない, 確かめた数, 伝播でも出ない, PAIRROW 型でない] (伝播でも出ないものが 1 つ以上ある腕)、cut = 途中で打ち切り")
for d in D:
    for a in A:
        for k, c in (d["info"][a].get("conf") or {}).items():
            if c["newp"]: print("  ", d["p"], a, k, [c[q] for q in ("rows2", "pairs", "new1", "probed", "newp", "newx")], "cut" if c.get("cut") else "")
print("\n係数強化で数えが変わった腕 (締め整・締め・行止・xcut):")
f = lambda r: (r["tight_int"], r["tight"], r["dead"], r.get("xcut", 0))
for d in D:
    for a in A:
        for x in "tgm":
            q = d["res"].get(f"{a}+{x}")
            if q and f(q) != f(d["res"][a]): print("  ", d["p"], a, "+" + x, f(d["res"][a]), "→", f(q))
print("強化が動いた行の数 (係数の締め・公約数で強く・MIR の行):", {a: [int(sum(d["info"][a].get(z, 0) for d in D)) for z in ("rows", "tightened", "gcd_stronger", "mir")] for a in A if a not in ("prea", "chaina")})
print("根で締まった整数列の境界:", {d["p"]: {a: d["root"][a][2] for a in A if d["root"][a][2]} for d in D if any(d["root"][a][2] for a in A)})
print("説明の長さ [前, 後, 回数]:", {d["p"]: d["expl"] for d in D if d["expl"]})
print("解を切った腕:", {d["p"]: d["cuts_solution"] for d in D if d["cuts_solution"]}, "解なし:", [d["p"] for d in D if not d["sol"]])
print("ダイブが足りない:", {d["p"]: d["dives"] for d in D if d["dives"] != [20, 20]})
