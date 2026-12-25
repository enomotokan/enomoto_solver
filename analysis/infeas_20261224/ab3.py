"""P58 3 腕 (def・HEURBAL・CUTINF 12) の集計: python3 ab3.py res...jsonl [--limit 300]
比は (秒 + 1) の幾何平均 (def を 1 とする) と問題の bootstrap (1 万回) の 95% 区間。未解決は制限時間とみなす。
4T で 0 以外の値が出る差のうち、ノード数まで同じ問題 (道筋が同じ = 差は台の揺れ) は別に数える。"""
import json, math, random, sys
lim = float(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 300.0
for f in [a for a in sys.argv[1:] if a.endswith(".jsonl")]:
    R = {}
    for r in map(json.loads, open(f)): R.setdefault(r["problem"], {})[r["tag"]] = r["result"]
    arms = sorted({t for d in R.values() for t in d}); base = next(a for a in arms if a.endswith("def")); others = [a for a in arms if a != base]
    ok = lambda x: x["status"] in ("optimal", "infeasible", "unbounded")
    sec = lambda x: min(x["time"], lim) if ok(x) else lim
    full = {p: d for p, d in R.items() if all(a in d and d[a]["status"] != "crash" for a in arms)}
    print(f"## {f.split('/')[-1]}: {len(R)} 問、3 腕そろい {len(full)} 問、解けた数", {a: sum(ok(d[a]) for d in full.values()) for a in arms})
    for p, d in full.items():
        z = [d[a].get("objective") for a in arms if ok(d[a]) and d[a].get("objective") is not None]
        if z and max(z) - min(z) > 1e-4 * max(1.0, abs(z[0])): print("  最適値の食い違い", p, z)
    for a in others:
        same = {p for p, d in full.items() if d[a].get("nodes") == d[base].get("nodes") and d[a].get("objective") == d[base].get("objective") and ok(d[a]) and ok(d[base])}
        for nm, ps in (("全問", list(full)), ("道筋が違う問", [p for p in full if p not in same])):
            L = [math.log((sec(full[p][a]) + 1) / (sec(full[p][base]) + 1)) for p in ps]
            if not L: continue
            rng = random.Random(1); B = sorted(sum(rng.choices(L, k=len(L))) / len(L) for _ in range(10000))
            print(f"  {a} {nm} {len(L)}: 比 {math.exp(sum(L)/len(L)):.3f} [{math.exp(B[250]):.3f}, {math.exp(B[9749]):.3f}]、総秒 {sum(sec(full[p][a]) for p in ps):.0f} / def {sum(sec(full[p][base]) for p in ps):.0f}")
        top = sorted(full, key=lambda p: -abs(math.log((sec(full[p][a]) + 1) / (sec(full[p][base]) + 1))))[:8]
        print("    差の大きい順:", "、".join(f"{p} {sec(full[p][base]):.1f}→{sec(full[p][a]):.1f}{'(道筋同じ)' if p in same else ''}" for p in top))
