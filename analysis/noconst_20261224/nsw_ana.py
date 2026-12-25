"""1 問を種ごと・腕ごとに比べる: python3 nsw_ana.py res.jsonl ...。比は (秒 + 10) の相乗平均、区間は種で引き直す bootstrap 95%。"""
import collections, json, math, random, sys
R = collections.defaultdict(dict)
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); x = r["result"]; ok = x["status"] in ("optimal", "infeasible")
        R[r["problem"], r["seed"]][r["tag"].split("_", 1)[1]] = (min(x.get("time") or r["tl"], r["tl"]) if ok else r["tl"], x.get("nodes"), x.get("objective"), x["status"])
A = collections.defaultdict(list); g = lambda v: math.exp(sum(v) / len(v))
for (p, s), d in sorted(R.items()):
    print(p, "種", s, " ".join("%s %.1f(%s)%s" % (a, t[0], t[1], "" if t[3] == "optimal" else t[3]) for a, t in sorted(d.items())), "値", {round(t[2], 5) for t in d.values() if t[2] is not None})
    for a in d:
        if a != "def" and "def" in d: A[p, a].append(math.log((d[a][0] + 10) / (d["def"][0] + 10)))
for (p, a), v in sorted(A.items()):
    q = random.Random(1); b = sorted(g(q.choices(v, k=len(v))) for _ in range(4000)); print(p, a, len(v), "%.3f [%.3f, %.3f]" % (g(v), b[100], b[3899]), "遅い種", sum(x > 0.05 for x in v), "速い種", sum(x < -0.05 for x in v))
