"""std58.py の結果を種ごとに並べる: python3 cmp.py <結果.jsonl> ...。問題ごとに秒の比の幾何平均 [±2 標準誤差] を、全部と、pge が働いた組・働かない組に分けて出す"""
import json, math, sys
for f in sys.argv[1:]:
    R = {(r["p"], int(r.get("s", 1)), r["a"]): r for r in map(json.loads, open(f))}; G = {}; print("==", f)
    for (p, s, a), e in sorted(R.items()):
        if a != "pge" or (p, s, "pg") not in R: continue
        d = R[p, s, "pg"]; x = e["time"] / d["time"]; b = p.split("__")[0]
        for k in ("全部", "働いた" if e["fired"] else "働かない"): G.setdefault((b, k), []).append(math.log(x))
        print(f"{p} 種{s} 既定 {d['status']} {d['nodes']} {d['time']:.1f} {d['obj']:.8g} / pge {e['status']} {e['nodes']} {e['time']:.1f} {e['obj']:.8g} 比 {x:.2f} 働き {e['fired']}")
    for k, v in sorted(G.items()):
        m = sum(v) / len(v); se = (sum((y - m) ** 2 for y in v) / max(len(v) - 1, 1) / len(v)) ** .5
        print(*k, len(v), f"組 {math.exp(m):.2f} [{math.exp(m - 2 * se):.2f}, {math.exp(m + 2 * se):.2f}]")
