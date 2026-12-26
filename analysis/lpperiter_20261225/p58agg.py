"""P58 の札なし (def) と札つき (第 2 引数、既定 tiny) を種ごとに比べる。使い方: python3 p58agg.py <結果.jsonl> [腕の名]
全体の秒 (時間切れは上限の秒) と根の LP の秒を分けて出す。比は 腕 / def の SGM (1 秒ずらし、根の LP は 0.1 秒ずらし)。"""
import json, math, sys, collections
arm = sys.argv[2] if len(sys.argv) > 2 else "tiny"
R = collections.defaultdict(dict)
for l in open(sys.argv[1]):
    r = json.loads(l); R[(r["problem"], r["seed"])]["def" if r["tag"] == "rdef" else r["tag"]] = r["result"]
prs = {k: v for k, v in R.items() if "def" in v and arm in v}
def sgm(it, sh):
    L = [math.log((b + sh) / (a + sh)) for a, b in it]
    return "%.3f (%d 組)" % (math.exp(sum(L) / len(L)), len(L)) if L else "-"
ch = {k: v for k, v in prs.items() if (v["def"]["nodes"], v["def"]["objective"]) != (v[arm]["nodes"], v[arm]["objective"])}
ok = lambda r: r["status"] in ("optimal", "infeasible")
print("組", len(prs), "解けた def/", arm, sum(ok(v["def"]) for v in prs.values()), sum(ok(v[arm]) for v in prs.values()), "ノード数か値が違う組", len(ch))
T = lambda d, f: [(v["def"][f] or 0, v[arm][f] or 0) for v in d.values()]
print("全体の秒 比", sgm(T(prs, "time"), 1))
both = {k: v for k, v in prs.items() if ok(v["def"]) and ok(v[arm])}
print("  両方解けた", sgm(T(both, "time"), 1))
for s in sorted({k[1] for k in prs}):
    print("  種", s, sgm(T({k: v for k, v in prs.items() if k[1] == s}, "time"), 1))
print("根の LP の秒 比", sgm(T(prs, "root_lp_time"), 0.1), " def 1 秒以上だけ", sgm([x for x in T(prs, "root_lp_time") if x[0] >= 1], 0.1))
for k, v in both.items():
    a, b = v["def"]["objective"], v[arm]["objective"]
    if a is not None and b is not None and abs(a - b) > 1e-6 * max(1, abs(a)): print("値の食い違い", k, a, b)
print("差の大きい組 (比 1.3 倍・2 秒以上):")
for k, v in sorted(prs.items(), key=lambda kv: kv[1][arm]["time"] / kv[1]["def"]["time"]):
    a, b = v["def"]["time"], v[arm]["time"]
    if abs(a - b) > 2 and max(a, b) > 1.3 * min(a, b): print("  %-28s 種 %d  %7.1f -> %7.1f  ノード %s -> %s  %s/%s" % (*k, a, b, v["def"]["nodes"], v[arm]["nodes"], v["def"]["status"], v[arm]["status"]))
