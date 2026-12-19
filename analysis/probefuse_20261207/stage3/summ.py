"""段 3 の計測 (res.jsonl) の腕ごとのまとめ: 解けた数・時間の合計・時間の幾何平均 (時間切れは上限)・誤答の疑い (目的値の食い違い)。
python3 summ.py [res.jsonl]"""
import json, sys, math
from collections import defaultdict
f = sys.argv[1] if len(sys.argv) > 1 else "analysis/probefuse_20261207/stage3/res.jsonl"
R = defaultdict(dict)
for l in open(f):
    x = json.loads(l)
    R[(x["problem"], x["threads"])][x["arm"]] = x["result"]
arms = sorted({a for v in R.values() for a in v}, key=lambda a: (a != "def", a))
for t in sorted({t for (_, t) in R}):
    print(f"\n## {t}T")
    tot = {a: [0, 0.0, 0.0, 0] for a in arms}
    diff = []
    for (p, tt), v in sorted(R.items()):
        if tt != t or not all(a in v for a in arms):
            continue
        objs = {a: v[a]["objective"] for a in arms if v[a]["status"] == "optimal"}
        if len(objs) > 1 and max(objs.values()) - min(objs.values()) > 1e-6 * (1 + max(abs(o) for o in objs.values())):
            diff.append((p, objs))
        for a in arms:
            r = v[a]
            tm = min(r["time"] or 60.0, 60.0)
            tot[a][0] += r["status"] in ("optimal", "infeasible")
            tot[a][1] += tm
            tot[a][2] += math.log(tm + 1.0)
            tot[a][3] += 1
        ts = [v[a]["time"] for a in arms]
        if max(ts) > 1.0 and max(ts) / max(min(ts), 0.01) > 1.3:
            print(f"- {p}: " + ", ".join(f"{a} {v[a]['status'][:3]} {v[a]['time']:.1f}" for a in arms))
    for a in arms:
        n = tot[a][3]
        print(f"- 計 {a}: 解けた {tot[a][0]} / {n}、時間の合計 {tot[a][1]:.0f} 秒、幾何平均 (+1) {math.exp(tot[a][2] / max(n, 1)) - 1:.2f} 秒")
    print(f"- 目的値の食い違い: {diff if diff else 'なし'}")
