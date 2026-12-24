#!/usr/bin/env python3
"""今の既定 (combo_new) と、分枝の束・前処理と解探しの束を両方とも前の形にした版 (combo_old) の比。使い方: cmp.py 結果.jsonl [腕 基準]
比は (秒 + 10) の比の幾何平均 (1 未満なら腕が速い)、区間は問題を引き直す 95%。時間切れは制限時間の秒と数える。
同じ道筋とみなす組 (状態・ノード数・目的値・根の下界・最初の解の値が同じ。1T だけ。0 ノードの問題では道筋の小さな違いを見落としうる) は比 1 とする (秒の揺れだけなので)。何も直さない比も出す。"""
import json, math, random, sys
A, D = (sys.argv[2:4] + ["combo_new", "combo_old"])[:2] if len(sys.argv) > 3 else ("combo_new", "combo_old")
R = {}
for l in open(sys.argv[1]):
    r = json.loads(l); R[r["tag"], r["problem"], r["seed"], r["threads"]] = r
def ok(r): return r["result"].get("status") == "optimal"
def sec(r): return min(r["result"]["time"], r["tl"]) if ok(r) else r["tl"]
def key(r):
    x = r["result"]; return x.get("status"), x.get("nodes"), x.get("objective"), x.get("root_bound"), x.get("first_solution_objective")
def ci(v):
    if not v: return "-"
    rnd = random.Random(0); m = sorted(sum(rnd.choices(v, k=len(v))) / len(v) for _ in range(4000))
    return "%.3f [%.3f, %.3f] (%d 問)" % (math.exp(sum(v) / len(v)), math.exp(m[100]), math.exp(m[3899]), len(v))
for s, t in sorted({(k[2], k[3]) for k in R}):
    raw, sp, same, nd, na = {}, {}, 0, 0, 0
    for p in sorted({k[1] for k in R}):
        d, a = R.get((D, p, s, t)), R.get((A, p, s, t))
        if not d or not a: continue
        raw[p] = math.log((sec(a) + 10) / (sec(d) + 10)); eq = t == 1 and key(a) == key(d); same += eq; sp[p] = 0.0 if eq else raw[p]
        nd += ok(d); na += ok(a)
        if ok(a) != ok(d): print("  解けた・解けないが違う:", p, "%s %.1f / %s %.1f" % (D, sec(d), A, sec(a)))
        if ok(a) and ok(d) and abs(a["result"]["objective"] - d["result"]["objective"]) > 1e-6 * max(1, abs(d["result"]["objective"])): print("  目的値が違う:", p, d["result"]["objective"], a["result"]["objective"])
        if a["result"].get("warn") or d["result"].get("warn"): print("  警告:", p)
    print("== %dT 種 %d: 解けた数 %s %d / %s %d、同じ道筋 %d" % (t, s, D, nd, A, na, same))
    N3, T1 = {"mc11", "timtab1", "noswot"}, {"10teams"}
    for name, v in (("そのまま", raw), ("同じ道筋 = 1", sp)):
        for ex, lab in ((set(), "全部"), (N3, "mc11・timtab1・noswot 抜き"), (T1, "10teams 抜き"), (N3 | T1, "4 問とも抜き")):
            print("  %-12s %-28s %s" % (name, lab, ci([x for p, x in v.items() if p not in ex])))
    o = sorted(sp, key=sp.get)
    for lab, q in (("速い", o[:10]), ("遅い", o[::-1][:12])):
        print("  " + lab + ": " + "、".join("%s %.2f (%.1f → %.1f)" % (p, math.exp(sp[p]), sec(R[D, p, s, t]), sec(R[A, p, s, t])) for p in q if abs(sp[p]) > 0.03))
