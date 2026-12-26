"""束の 4T の比べ (直列の秒): python3 k4_ana.py res_k_b4.jsonl 基準の札 腕の札。(秒 + 10) の相乗平均の比、区間は問題で引き直す。"""
import collections, json, math, random, sys
R = {(r["problem"], r["seed"], r["tag"]): r["result"] for r in map(json.loads, open(sys.argv[1]))}; A, B = sys.argv[2:4]
ks = sorted((p, s) for p, s, t in R if t == A and (p, s, B) in R); tm = lambda k, t: R[(*k, t)].get("time") or 0.0
g = collections.defaultdict(list)
for k in ks: g[k[0]].append((k[1], math.log((tm(k, B) + 10) / (tm(k, A) + 10))))
def pr(n, ps):
    w = [(sum(x for _, x in g[p]), len(g[p])) for p in ps]; e = lambda v: math.exp(sum(a for a, _ in v) / sum(b for _, b in v)); r = random.Random(1)
    bs = sorted(e(r.choices(w, k=len(w))) for _ in range(4000)); print("%s: %.3f [%.3f, %.3f] (%d 組)" % (n, e(w), bs[100], bs[3899], sum(b for _, b in w)))
pr("全部", list(g)); pr("3 問を除いて", [p for p in g if p not in ("mc11", "timtab1", "noswot")])
for s in sorted({k[1] for k in ks}): v = [x for p in g for t, x in g[p] if t == s]; print("  種 %d: %.3f" % (s, math.exp(sum(v) / len(v))))
ok = lambda k, t: R[(*k, t)]["status"] == "optimal"
print("解けた数 %d → %d" % (sum(ok(k, A) for k in ks), sum(ok(k, B) for k in ks)), collections.Counter(R[(*k, t)]["status"] for k in ks for t in (A, B)))
print("食い違い", [k for k in ks if ok(k, A) and ok(k, B) and abs(R[(*k, A)]["objective"] - R[(*k, B)]["objective"]) > 1e-6 * max(1, abs(R[(*k, A)]["objective"]))] or "なし")
print("解けなくなった", [k for k in ks if ok(k, A) and not ok(k, B)], "解けるようになった", [k for k in ks if ok(k, B) and not ok(k, A)])
o = sorted(ks, key=lambda k: -math.log((tm(k, B) + 10) / (tm(k, A) + 10)))
for k in o[:14] + o[-14:]: print("  %s 種 %d %.1f → %.1f 秒、ノード %s → %s" % (*k, tm(k, A), tm(k, B), R[(*k, A)].get("nodes"), R[(*k, B)].get("nodes")))
