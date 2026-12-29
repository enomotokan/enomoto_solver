"""2 つ目の表: python3 count.py [res_count.jsonl] → 既定の最初の根のループの止まり方の数と、5 巡の決まりで止まった問題の続き (K1・K2)。
伸び = (続けた側の終わりの下界 − 既定の終わりの下界) ÷ 隙間 (既知の最良値 − 根の LP の値)。値はすべて最小化の向き・元の問題の目的の定数込み。"""
import json, sys
from collections import Counter, defaultdict
sys.path.insert(0, "../binpackcut_20261229"); from run_opt import opt
R = defaultdict(dict)
for r in map(json.loads, open(sys.argv[1] if len(sys.argv) > 1 else "res_count.jsonl")): R[r["p"]][r["arm"]] = r
base = {p: a["D"] for p, a in R.items() if "__q" not in p and "D" in a}
print("既定の最初の根のループの止まり方 (元の並び)", len(base), Counter(d["loops"][0]["stop"]["reason"] if d["loops"] else "ループの終わりに着かない・カットの前に解けた" for d in base.values()))
rel = lambda a, b: (a - b) if abs(a - b) > 1e-9 * max(1, abs(a), abs(b)) else 0.0  # noqa: E731
print("\n| 問題 | 根の LP | 既定の終わり (巡) | 最良値 | K1 の終わり (理由・巡) | K1 伸び | K1 余分の手間 | K2 の終わり (理由・巡) | K2 伸び | 1% に着く巡 (止め所から) | そこまでの余分の手間 | K2 全部の余分の手間 |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
G = {"K1": defaultdict(list), "K2": defaultdict(list)}
for p in sorted(R):
    a = R[p]; d = a.get("D")
    if not d or not d["loops"] or d["loops"][0]["stop"]["reason"] != "intobj_stall": continue
    s = d["loops"][0]["stop"]; b = p.split("__q")[0]; z = opt(b); lp = s["obj0"]; gap = z - lp if z is not None else None; tk = s["tk_loop"]; c = [p, f"{lp:.8g}", f"{s['obj1']:.8g} ({s['rounds']})", f"{z:.8g}" if z is not None else "—"]
    for k in ("K1", "K2"):
        r = a.get(k)
        if not r or not r["loops"]: c += ["測れない", "—", "—"] + (["—", "—"] if k == "K2" else []); continue
        t = r["loops"][0]["stop"]; g = rel(t["obj1"], s["obj1"]) / gap if gap and gap > 0 else float("nan"); G[k][b].append((p, g)); ex = t["tk_loop"] / tk - 1
        c += [f"{t['obj1']:.8g} ({t['reason']} {t['rounds']})", f"{g:+.1%}"]
        if k == "K2":
            hit = next(((x[0] - s["rounds"], x[2] / tk - 1) for x in r["loops"][0]["rounds"] if x[0] >= s["rounds"] and gap and rel(x[1], s["obj1"]) >= 0.01 * gap), None)
            c += [str(hit[0]) if hit else "—", f"{hit[1]:.2f} 倍" if hit else "—"]
        c += [f"{ex:.2f} 倍"]
    print("| " + " | ".join(c) + " |")
for k, v in G.items():
    up = {b: [(p, round(g, 3)) for p, g in L if g >= 0.01] for b, L in v.items()}
    print(f"\n{k}: 止まった問題 {len(v)}、1% 以上伸びた問題 {sum(map(bool, up.values()))}:", {b: u for b, u in up.items() if u})
