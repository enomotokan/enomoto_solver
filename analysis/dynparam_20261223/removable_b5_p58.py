#!/usr/bin/env python3
"""B5 の束を P58 で既定と比べる集計。使い方: removable_b5_p58.py 結果.jsonl [束の札] [既定の札]"""
import json, math, random, sys
f = sys.argv[1]
A = sys.argv[2] if len(sys.argv) > 2 else "b5p_all"
D = sys.argv[3] if len(sys.argv) > 3 else "b5p_def"
R = {}
for l in open(f):
    r = json.loads(l)
    R[r["tag"], r["problem"], r["seed"]] = r
def res(r): return r.get("result") or {}
def sec(r):
    x = res(r)
    return min(x.get("time", r["tl"]), r["tl"]) if x.get("status") == "optimal" else r["tl"]
seeds = sorted({k[2] for k in R})
probs = sorted({k[1] for k in R})
def ci(v):
    rnd = random.Random(0)
    m = sorted(sum(rnd.choices(v, k=len(v))) / len(v) for _ in range(4000))
    return math.exp(sum(v) / len(v)), math.exp(m[100]), math.exp(m[3899])
allp = {}
for s in seeds:
    v = []; nd = na = same = 0
    for p in probs:
        d, a = R.get((D, p, s)), R.get((A, p, s))
        if not d or not a: continue
        x = math.log((sec(a) + 10) / (sec(d) + 10)); v.append(x); allp.setdefault(p, []).append((x, s, sec(d), sec(a)))
        od, oa = res(d).get("status") == "optimal", res(a).get("status") == "optimal"
        nd += od; na += oa
        same += res(d).get("nodes") == res(a).get("nodes")
        if od and oa:
            f1, f2 = res(d)["objective"], res(a)["objective"]
            if abs(f1 - f2) > 1e-6 * max(1, abs(f1)) + 1e-6: print("目的値が違う(許容の幅を確かめる)", p, s, f1, f2)
        if res(d).get("warn") or res(a).get("warn"): print("警告", p, s, res(d).get("warn"), res(a).get("warn"))
    print("種 %s: %d 問 比 %.3f [%.3f, %.3f] 解けた数 既定 %d 束 %d ノード数が同じ %d" % (s, len(v), *ci(v), nd, na, same))
m = {p: sum(x[0] for x in v) / len(v) for p, v in allp.items()}
print("まとめ(問題ごとに種をならす): %.3f [%.3f, %.3f]" % ci(list(m.values())))
o = sorted(m, key=m.get)
for t, q in (("速い", o[:10]), ("遅い", o[::-1][:14])):
    print(t)
    for p in q: print("  %-24s %.2f  %s" % (p, math.exp(m[p]), " ".join("種%s %.1f→%.1f" % (s, d, a) for _, s, d, a in allp[p])))
