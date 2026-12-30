"""対照 G2 の表: python ctrlsum.py res_ctrl.jsonl res.jsonl → 1 ラウンド増やした後にも残る上乗せ (L・全部) と手間"""
import sys, json
seen = set(); T = []
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)):
        k = (r["p"], r["pt"])
        if "arm" not in r or k in seen or "C+G+G2" not in r["arm"] or r["zstar"] is None: continue
        g = r["zstar"] * r["sense"] - r["off_a"] - r["base"]
        if g <= 1e-7 * max(1, abs(r["zstar"])): continue
        seen.add(k); a = {k: min(1, (v["z"] + r["off"] - r["off_a"] - r["base"]) / g) if v["ok"] else None for k, v in r["arm"].items()}; d = lambda u, v: None if a[u] is None or a[v] is None else a[u] - a[v]; s = r["st"]
        T.append((r["pt"], r["p"], d("C+G+L", "C+G"), d("C+G+L+R+RL", "C+G"), d("C+G+G2", "C+G"), d("C+G+G2+L", "C+G+G2"), d("C+G+G2+L+R+RL", "C+G+G2"), d("C+G+L", "C+G+G2"), s["L"]["sec"], s["G2"]["sec_all"], r["arm"]["C+G"]["sec"], r["arm"]["C+G+L"]["sec"], r["viol"]["G2"][0] if "G2" in r.get("viol", {}) else None))
q = lambda v: "-" if v is None else f"{v:.3f}"
for pt in "ab":
    U = [t for t in T if t[0] == pt]; print(f"\n## ({pt}) {len(U)} 問\n| 問題 | L | 全部 | G2 (1 ラウンド) | G2 の後の L | G2 の後の全部 | L − G2 | 秒 L | 秒 G2 | LP 秒 C+G | LP 秒 C+G+L |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for t in sorted(U, key=lambda t: -(t[3] or 0)):
        if max(t[2] or 0, t[3] or 0) >= 0.01: print("| " + " | ".join([t[1]] + [q(v) for v in t[2:8]] + [f"{v:.1f}" for v in t[8:12]]) + " |")
    for n, i in (("G2 の後の L", 5), ("G2 の後の全部", 6), ("L が G2 より 0.01 以上大きい", 7)): print(n, "≥0.01:", sum((t[i] or 0) >= 0.01 for t in U), "≥0.03:", sum((t[i] or 0) >= 0.03 for t in U), "≥0.1:", sum((t[i] or 0) >= 0.1 for t in U))
print("G2 の違反", sum(t[12] or 0 for t in T))
