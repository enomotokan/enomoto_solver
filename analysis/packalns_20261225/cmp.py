"""def / pack の比べ。python3 cmp.py res.jsonl"""
import json, sys, math
d = {}
for l in open(sys.argv[1]):
    r = json.loads(l); d.setdefault((r["problem"], r["seed"], r["nt"]), {})[r["tag"]] = r
same = diff = tl = 0
f = lambda r: f'{r["result"].get("status")} {r["result"].get("objective")} 下界 {r["result"].get("bound")} n{r["result"].get("nodes")} {r["result"].get("time", 0):.1f}s dp{r["packdp"]}'
for k, v in d.items():
    if "def" not in v or "pack" not in v: print("片方だけ", k, list(v)); continue
    a, b = v["def"], v["pack"]; g = lambda r: tuple(r["result"].get(x) for x in ("status", "objective", "nodes")); used = bool(b["packdp"])
    if g(a) == g(b) and not used and a["result"]["status"] == "optimal": same += 1; continue
    if g(a)[:2] == g(b)[:2] and a["result"]["status"] != "optimal" and not used and len(d) > 50: tl += 1; continue
    diff += 1; print(k, "| def", f(a), "| pack", f(b), "| highs " + f(v["highs"]) if "highs" in v else "")
print("組", len(d), "同じ道筋", same, "時間切れで同じ値", tl, "違う・packdp が動いた", diff)
