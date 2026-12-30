"""答えの食い違い: 両腕とも optimal なのに目的値が違う組と、片腕の optimal がもう片腕の [下界, 解] に反する組を並べる。向き (最小化・最大化) は下界と解の大小で決める。
python3 mism.py 結果.jsonl ..."""
import json, sys
from collections import defaultdict
for f in sys.argv[1:]:
    R = defaultdict(dict)
    for r in map(json.loads, open(f)):
        if "result" in r: R[(r["problem"], r["seed"])][r["tag"].split("_t")[0]] = r["result"]
        else: R[(r["name"], r["seed"])][r["arm"]] = r
    n = o = 0
    for k, v in sorted(R.items()):
        if len(v) < 2: continue
        n += 1; a, b = list(v.values())[:2]; oa, ob = a.get("objective"), b.get("objective")
        if a.get("status") == b.get("status") == "optimal":
            o += 1
            if abs(oa - ob) > 2.1e-4 * max(1, abs(oa)): print("  食い違い", f, k, oa, ob)
        for x, y in ((a, b), (b, a)):
            if x.get("status") != "optimal" or y.get("status") == "optimal": continue
            X, yo, yb = x["objective"], y.get("objective"), y.get("bound"); t = 2.1e-4 * max(1, abs(X))
            if yo is None or yb is None: continue
            s = 1 if yo >= yb else -1
            if s * (yo - X) < -t or s * (yb - X) > t: print("  範囲の外", f, k, X, yo, yb)
        for x in (a, b):
            if x.get("status") not in ("optimal", "time_limit"): print("  状態", f, k, x.get("status"))
    print(f, "組", n, "両方最適", o)
