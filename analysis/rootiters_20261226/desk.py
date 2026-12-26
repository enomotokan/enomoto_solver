"""競いの腕の入れ替えの机上の見積り: python desk.py。U = 尺度なし (hd51 の単独)、H = HARRIS_D=1 の尺度なし (同)、S = 尺度つき (root51 の G5SEQ_SCALE=f)。
2 本を反復の数で交互に進めると、少ない側の反復 k で止まるので、秒 = k × (両腕の 1 反復の秒の和)。LCG の分は入れない。比は U+S (今の形) に対して。"""
import json, math, os
W = os.path.dirname(os.path.abspath(__file__)); A = {}
for r in map(json.loads, open(f"{W}/hd51.jsonl")):
    A.setdefault(r["lp"], {})["H" if r["env"] else "U"] = (r["iters"] if r["status"] == "Optimal" else math.inf, r["secs"] / r["iters"])
for r in map(json.loads, open(f"{W}/root51.jsonl")):
    if r["env"] != "-" and "lp_s" in r: A[r["p"]]["S"] = (r["iters"], r["lp_s"] / r["iters"])
M = {r["lp"]: (r["m"] + r["n"]) / 2 for r in map(json.loads, open(f"{W}/hd51.jsonl"))}
C = ["U+S", "U+H", "S+H", "U", "S", "H", "L>S"]  # L>S = 尺度なしで上限 L まで進み、その後は尺度つきだけ
X = {c: [] for c in C}
print(f"{'問題':28}" + "".join(f"{c:>8}" for c in C) + "   反復 U / S / H")
for p, a in A.items():
    if "S" not in a: continue
    t = {}
    for c in C[:-1]:
        k = min(a[x][0] for x in c.split("+")); t[c] = k * sum(a[x][1] for x in c.split("+"))
    t["L>S"] = M[p] * a["U"][1] + t["S"]
    print(f"{p:28}" + "".join(f"{t[c]:8.1f}" for c in C) + "   " + " / ".join(str(a[x][0]) for x in "USH"))
    if math.isfinite(t["U+S"]):
        for c in C: X[c].append(math.log((min(t[c], 300) + 1) / (min(t["U+S"], 300) + 1)))
for c in C:
    l = X[c]; m = sum(l) / len(l); s = math.sqrt(sum((x - m) ** 2 for x in l) / (len(l) - 1) / len(l)); print(c, f"{math.exp(m):.3f} [{math.exp(m - 2.1 * s):.3f}, {math.exp(m + 2.1 * s):.3f}] n={len(l)}")
